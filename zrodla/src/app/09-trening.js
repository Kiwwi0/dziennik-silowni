/* ====================== TRYB TRENINGU ====================== */
function syncWorkout(){
  const el = $('#workout');
  if (!ACTIVE || !ui.showWorkout){ if (!el.hidden){ el.hidden = true; el.innerHTML = ''; } lockBody(); return; }
  if (el.hidden || !el.firstChild) renderWorkout();
}
// ćwiczenie „otwarte” = nie pominięte i ma niezrobione serie; „zakończone” = pominięte albo wszystkie serie zrobione
const exOpen = x => !!x && !x.skip && x.sets.some(s => !s.done);
const nextWorkSet = x => x.sets.findIndex(s => !s.done && !isWarm(s));   // F2: najbliższa niezrobiona seria robocza (−1 = brak)
const exFin = x => !!x && (x.skip || (x.sets.length > 0 && x.sets.every(s => s.done)));
// czeka pytanie o zapas po ostatniej serii: karta zostaje na swoim miejscu na liście (zwinięta od B1b), aż padnie odpowiedź albo następna seria
const rirPending = x => !x.skip && S.settings.askRir !== false && ACTIVE.rirAsk && ACTIVE.rirAsk.key === x.key && x.sets[ACTIVE.rirAsk.j] && x.sets[ACTIVE.rirAsk.j].done && x.sets[ACTIVE.rirAsk.j].rir == null;
// zakończone ćwiczenia (całe superserie razem) na górę listy, reszta w dotychczasowej kolejności.
// Zmienia kolejność w ACTIVE.ex, więc indeksy minutnika przeliczamy po kluczach. Zwraca true, gdy coś się przesunęło.
function floatDone(){
  const L = ACTIVE.ex, groups = [];
  for (let i = 0; i < L.length;){ const b = ssRange(L, i)[1]; groups.push(L.slice(i, b + 1)); i = b + 1; }
  const fin = g => g.every(x => exFin(x) && !rirPending(x)), order = [...groups.filter(fin), ...groups.filter(g => !fin(g))].flat();
  if (order.every((x, k) => x === L[k])) return false;
  const T = ACTIVE.timer, fKey = T && T.focus != null ? L[T.focus]?.key : null, wKey = T && T.kind === 'work' ? L[T.i]?.key : null;
  ACTIVE.ex = order;
  if (fKey) T.focus = order.findIndex(x => x.key === fKey); if (wKey) T.i = order.findIndex(x => x.key === wKey);
  return true;
}
// czas treningu bez przerw dłuższych niż 2 h
const woElapsed = () => Math.max(0, (Date.now() - ACTIVE.startedAt - (ACTIVE.idle || 0)) / 1000);
function curIndex(){
  if (ACTIVE.timer && ACTIVE.timer.focus != null && exOpen(ACTIVE.ex[ACTIVE.timer.focus])) return ACTIVE.timer.focus;
  if (ACTIVE.focusKey){ const f = ACTIVE.ex.findIndex(x => x.key === ACTIVE.focusKey); if (f >= 0 && exOpen(ACTIVE.ex[f])) return f; }
  return ACTIVE.ex.findIndex(x => exOpen(x));
}
const PLATES = [25, 20, 15, 10, 5, 2.5, 1.25];
function platesHTML(i){
  const x = ACTIVE.ex[i]; if (getEx(x.exId).equipment !== 'Sztanga') return '';
  const s = x.sets.find(t => !t.done) || x.sets[x.sets.length - 1]; const kg = s && s.kg; const bar = +S.settings.bar || 20;
  if (!kg || kg <= bar) return kg && kg <= bar ? `<div class="plates" data-plates="${i}">Sam gryf (${bar} kg)</div>` : `<div class="plates" data-plates="${i}"></div>`;
  let side = (kg - bar) / 2; const out = [];
  for (const p of PLATES){ const n = Math.min(40, Math.floor((side + 1e-9) / p)); for (let k = 0; k < n; k++) out.push(p); side -= n * p; }
  const cls = p => p === 25 ? 'p25' : p === 20 ? 'p20' : p === 15 ? 'p15' : p === 10 ? 'p10' : p === 5 ? 'p5' : 'ps';
  return `<div class="plates" data-plates="${i}">Na stronę gryfu:${out.map(p => `<span class="plate ${cls(p)}">${fmtN(p)}</span>`).join('')}${side > 0.01 ? `<span>+ ${fmtN(Math.round(side * 100) / 100)} kg brakuje</span>` : ''}</div>`;
}
function tgtText(x, s){
  if (x.mode === 'time') return s.tSec != null ? `${s.tSec} s` + (s.tKg != null ? ` · ${fmtN(s.tKg)}` : '') : '–';
  if (s.tReps == null && s.tKg == null) return '–';
  return (s.tKg != null ? fmtN(s.tKg) + ' × ' : '') + (s.tReps ?? '–');
}
// Podpowiedź progresji (B4): ostatnio komplet → większy ciężar. Tylko rada: pola zmienia dopiero „Ustaw”.
function kgStep(exId, kg){ const eq = getEx(exId).equipment; if (eq === 'Hantle') return kg < 10 ? 1 : 2; if (eq === 'Kettlebell') return 4; return 2.5; }
const PROG_MAX = 0.10;   // E3-04: skok najwyżej ok. 10% ciężaru, ale nie mniejszy niż jeden krok sprzętu
const PROG_MISSES = 3;   // E3-06: po tylu treningach z rzędu bez kompletu rada, żeby zejść z ciężarem albo powtórzeniami
const PROG_EXTRA = 2;    // gdy jeden krok sprzętu to ponad 10% (lekkie hantle, wyciąg): skok dopiero po tylu powtórzeniach ponad cel w każdej serii (progresja podwójna)
const PROG_DROP = 0.05;  // E3-06: proponowane zejście z ciężarem (co najmniej 5%)
const kg2 = v => Math.round(v * 100) / 100;
const topKg = sets => Math.max(0, ...sets.map(s => s.kg || 0));
// Komplet: serie wspólne dla planu i treningu mają co najmniej tyle powtórzeń, ile cel bazowy (tBase; gdy go brak – obecny cel).
// n = ile serii miało ćwiczenie w tamtym treningu (zapis od B4-poprawki): przerwany trening (np. 1 z 3 serii) nie jest kompletem.
// Starsze zapisy bez n: porównywane tylko serie wspólne, jak dotąd.
function progHit(tgt, sets, planned){
  const t0 = tgt.find(v => v != null), n = Math.min(tgt.length, sets.length);
  if (Number.isInteger(planned) && sets.length < Math.min(planned, tgt.length)) return false;
  return n > 0 && tgt.slice(0, n).every((t, j) => (sets[j].reps ?? 0) >= (t ?? t0));
}
// Wszystkie zapisane występy ćwiczenia (na powtórzenia), od najnowszego; pick (cardPick) wybiera serie pasujące do karty.
function exHistory(exId, pick = e => e){
  const out = [];
  for (const s of SESS){ const e = sessEx(s).find(q => q.exId === exId && q.mode === 'reps'); if (e) out.push(pick(e)); }
  return out;
}
// ile ostatnich treningów z rzędu było bez kompletu; wcześniejsze z większym ciężarem niż następny (ktoś już zszedł z ciężarem) kończą liczenie
function progMisses(tgt, hist){
  let n = 0, newer = null;
  for (const e of hist){
    const top = topKg(e.sets);
    if (progHit(tgt, e.sets, e.n) || (newer != null && top > newer + 1e-9)) break;
    n++; newer = top;
  }
  return n;
}
// last = ostatni występ ćwiczenia, hist = występy od najnowszego (z last). Wynik:
// sets = proponowany ciężar dla każdej serii x.sets (każda od własnego ciężaru z ostatniego razu), up = czy to więcej niż ostatnio.
// F2: serie rozgrzewkowe (x.sets[j].warm) nie biorą udziału (ani cel, ani ciężar): w sets i down mają null, wsets i wdown to te same listy tylko dla serii roboczych.
function progSuggest(x, last, hist){
  const wi = x.sets.map((s, j) => j).filter(j => !isWarm(x.sets[j])), ws = wi.map(j => x.sets[j]);
  if (!last || x.mode === 'time' || last.mode === 'time' || !ws.length) return null;
  const tgt = ws.map(s => s.tBase ?? s.tReps); if (tgt.every(v => v == null)) return null;
  const ls = last.sets; const kg = topKg(ls); if (!kg) return null;
  const hit = progHit(tgt, ls, last.n);
  const n0 = Math.min(tgt.length, ls.length), t0 = tgt.find(v => v != null);
  const extra = hit && n0 > 0 && tgt.slice(0, n0).every((t, j) => (ls[j].reps ?? 0) >= (t ?? t0) + PROG_EXTRA);   // nadwyżka powtórzeń w każdej wspólnej serii
  // zapas powtórzeń (RIR) z ostatniej najcięższej serii, jeśli był wpisany (E3-18)
  const heavy = ls.filter(s => (s.kg || 0) >= kg - 1e-9), rir = heavy[heavy.length - 1].rir ?? null;
  const jump = hit && rir != null && rir >= 3 ? 2 : 1;
  const grow = w => {
    if (!w || !hit || rir === 0) return w;
    const step = kgStep(x.exId, w), max = w * PROG_MAX + 1e-9;
    if (step > max) return extra ? kg2(w + step) : w;   // jeden krok to ponad 10%: dopiero po nadwyżce powtórzeń, i tylko jeden krok
    return kg2(w + step * (jump === 2 && 2 * step <= max ? 2 : 1));
  };
  const from = ws.map((s, j) => ls[Math.min(j, ls.length - 1)].kg || null);
  const sets = from.map(w => w == null ? null : grow(w));
  const used = from.filter(w => w != null), mixed = used.some(w => w !== used[0]); if (!used.length) return null;
  const next = Math.max(...sets.filter(v => v != null)), up = from.some((w, j) => w != null && sets[j] > w);
  const d = from.map((w, j) => w == null ? null : kg2(sets[j] - w)).filter(v => v != null);
  const delta = d.length && d.every(v => v === d[0]) ? d[0] : null;   // wspólny przyrost wszystkich serii albo null
  const misses = hit ? 0 : progMisses(tgt, hist && hist.length ? hist : [last]);
  // E3-06: zejście o co najmniej 5%, w pełnych krokach sprzętu (lekkie hantle: jeden krok bywa większy niż 10%)
  const drop = w => { const st = kgStep(x.exId, w), v = kg2(w - st * Math.max(1, Math.ceil(w * PROG_DROP / st - 1e-9))); return v > 0 ? v : w; };
  const down = misses >= PROG_MISSES ? from.map(w => w == null ? null : drop(w)) : null;
  const full = a => a && x.sets.map((s, j) => isWarm(s) ? null : a[wi.indexOf(j)]);
  return {hit, kg, rir, next, up, mixed, delta, sets:full(sets), wsets:sets, misses, down:full(down), wdown:down, step:kgStep(x.exId, kg)};
}
function progHint(x, i, last){
  if (x.fromPlan) return '';   // ciężar wpisano w planie po ostatnim treningu (kgAt): rada liczona od ostatniego razu cofałaby świadomą zmianę
  const p = progSuggest(x, last, exHistory(x.exId, cardPick(x))); if (!p) return '';
  const at = `${fmtN(p.kg)} kg`;
  // „Ustaw” wpisuje ciężary `list` (seria po serii) i jest tylko wtedy, gdy któraś niezrobiona seria ma inny ciężar
  const btn = (list = p.sets) => x.sets.some((s, j) => !s.done && list[j] != null && Math.abs((s.kg || 0) - list[j]) > 1e-9)
    ? `<button class="btn sm" data-act="wProg" data-i="${i}" data-wk="${x.key}" data-kg="${list.map(v => v ?? '').join(',')}">Ustaw</button>` : '';
  // rada „zostań”: „Ustaw” wraca do ciężarów z ostatniego razu
  const stay = txt => `<div class="prog"><span>${txt}</span>${btn()}</div>`;
  if (p.hit && p.rir === 0) return stay(`Ostatnio komplet przy ${at}, ale bez zapasu (do upadku). Zostań przy tym ciężarze, aż zostanie 1–2 powtórzenia w zapasie.`);
  if (p.hit && !p.up) return stay(`Ostatnio wszystkie powtórzenia przy ${at}, ale następny skok (+${fmtN(p.step)} kg) to ponad 10% ciężaru. Najpierw dodaj powtórzenia: gdy zrobisz po ${PROG_EXTRA} ponad cel w każdej serii, podpowiem +${fmtN(p.step)} kg.`);
  if (p.hit){
    if (!x.sets.some((s, j) => !s.done && p.sets[j] != null && (s.kg || 0) < p.sets[j] - 1e-9)) return '';   // podwyżka już wpisana
    const what = !p.mixed ? `${fmtN(p.next)} kg` : p.delta ? `+${fmtN(p.delta)} kg w każdej serii` : `${p.wsets.map(v => v == null ? '–' : fmtN(v)).join(' / ')} kg`;
    const txt = p.rir != null && p.rir >= 3 ? `Ostatnio komplet przy ${at} i jeszcze 3+ w zapasie. Śmiało: <b>${what}</b>.` : `Ostatnio wszystkie powtórzenia przy ${at}. Spróbuj <b>${what}</b>.`;
    return `<div class="prog up">${svg('up','i s')}<span>${txt}</span>${btn()}</div>`;
  }
  if (p.misses >= PROG_MISSES){
    const dn = p.wdown.filter(v => v != null), what = dn.every(v => v === dn[0]) ? `${fmtN(dn[0])}\u00a0kg` : `${p.wdown.map(v => v == null ? '–' : fmtN(v)).join(' / ')}\u00a0kg`;
    return `<div class="prog"><span>Już ${p.misses} ${pl(p.misses, 'trening', 'treningi', 'treningów')} z rzędu bez kompletu przy ${at}. Weź mniej ciężaru (<b>${what}</b>) albo zmniejsz liczbę powtórzeń w planie.</span>${btn(p.down)}</div>`;
  }
  return stay(`Ostatnio nie wszystkie powtórzenia przy ${at}. Zostań przy tym ciężarze, aż zrobisz komplet.`);
}
const rirTxt = v => v >= 3 ? '3+' : String(v);
// postęp treningu: serie zrobione / wszystkie i szacunek czasu do końca (jak planTime: ~40 s na serię, przerwy, ~30 s na przejście)
function woProgress(){
  let tot = 0, done = 0, sec = 0; const open = ACTIVE.ex.filter(x => exOpen(x)), lastOpen = open[open.length - 1];
  for (const x of ACTIVE.ex){
    const o = x.skip ? [] : x.sets.filter(s => !s.done), d = x.sets.filter(s => s.done).length;   // pominięte: liczą się tylko zrobione serie
    tot += x.skip ? d : x.sets.length; done += d; if (!o.length) continue;
    sec += x.mode === 'time' ? o.reduce((a, s) => a + (+(s.sec ?? s.tSec) || 30), 0) : o.length * 40;
    if (!x.ssNext){ const k = ACTIVE.ex.indexOf(x); sec += ssRest(ACTIVE.ex, k) * (o.length - 1) + (x !== lastOpen ? ssRest(ACTIVE.ex, k, 'restAfter') : 0); }
    sec += 30;
  }
  const T = ACTIVE.timer; if (T && T.kind === 'rest') sec += Math.max(0, (T.endsAt - Date.now()) / 1000);
  return {tot, done, min:Math.max(1, Math.round(sec / 60))};
}
// pytanie o zapas (E5-01, B3): w pasku na dole, nad paskiem przerwy, więc nie przesuwa żadnej serii; przez RIR_GUARD_MS po pojawieniu ignoruje stuknięcia
// (drugie stuknięcie w ✓ następnej serii nie może zapisać zapasu). Wyłącznik: S.settings.askRir (Ustawienia: „Pytaj o zapas powtórzeń”).
const RIR_GUARD_MS = 400;
function rirBarHTML(){
  const A = ACTIVE && ACTIVE.rirAsk; if (!A || S.settings.askRir === false) return '';
  const i = ACTIVE.ex.findIndex(x => x.key === A.key), x = ACTIVE.ex[i], s = x && x.sets[A.j];
  if (!s || !s.done || x.skip || x.mode === 'time') return '';
  return `<div class="tb-rir" role="group" aria-label="Powtórzenia w zapasie po serii ${A.j + 1}"><div class="wrap"><span>Zapas · seria ${A.j + 1}</span>${[0, 1, 2, 3].map(v => `<button data-act="wRir" data-i="${i}" data-wk="${x.key}" data-j="${A.j}" data-v="${v}" aria-pressed="${s.rir === v}" aria-label="${v === 0 ? 'Zero, do upadku' : rirTxt(v) + ' w zapasie'}">${rirTxt(v)}</button>`).join('')}</div></div>`;
}
function wCard(x, i, cur, curR){
  const ex = getEx(x.exId); const doneN = x.sets.filter(s => s.done).length; const all = x.sets.length && doneN === x.sets.length;
  const whole = lastFor(x.exId), last = cardPick(x)(whole); const t = x.mode === 'time';
  const W = ACTIVE.timer && ACTIVE.timer.kind === 'work' && !ACTIVE.timer.fired ? ACTIVE.timer : null;
  const sp = ssPos(ACTIVE.ex, i);
  // rozwinięte jest tylko bieżące ćwiczenie (cała bieżąca superseria) i otwarte ręcznie („Pokaż”); ćwiczenie z wszystkimi seriami odhaczonymi zwija się od razu,
  // także przy nieodpowiedzianym pytaniu o zapas (po „Pokaż” pytanie nadal czeka przy ostatniej serii);
  // reszta zwinięta do jednej linii: zrobione ze skrótem serii, niezrobione z planem serii
  const isCur = curR && i >= curR[0] && i <= curR[1] && exOpen(x), manual = !!(ui.wOpen && ui.wOpen[x.key]);
  if (!isCur && !manual){
    const fin = exFin(x), setTxt = s => (isWarm(s) ? 'R ' : '') + (t ? (s.sec ?? s.tSec ?? '–') + ' s' : ((s.kg ?? s.tKg) != null ? fmtN(s.kg ?? s.tKg) + '×' : '') + (s.reps ?? s.tReps ?? '–'));
    const sum = (fin ? x.sets.filter(s => s.done) : x.sets).map(setTxt).join(' · ');
    const meta = x.skip ? 'Pominięte' + (doneN ? ` · ${doneN} z ${x.sets.length} serii` : '') : fin ? `${svg('check','i s')} ${esc(sum)}` : `${doneN} z ${x.sets.length} · ${esc(sum)}`;
    return `<article class="wex mini${fin ? ' alldone' : ' todo'}${x.skip ? ' skipped' : ''}${sp ? ' ss' + (sp.k < sp.n - 1 ? ' ss-link' : '') : ''}" id="wex-${x.key}"><div class="wex-h">${thumb(x.exId)}
      <div><span class="nm">${esc(ex.name)}</span><div class="meta">${meta}</div></div>
      <button class="btn sm" data-act="${x.skip ? 'wUnskip' : 'wOpenCard'}" data-i="${i}" data-wk="${x.key}">${x.skip ? 'Przywróć' : 'Pokaż'}</button><button class="iconbtn sm plain" data-act="wDelEx" data-i="${i}" data-wk="${x.key}" aria-label="Usuń ćwiczenie z treningu: ${esc(ex.name)}">${svg('trash','i s')}</button></div></article>`;
  }
  let h = `${sp && sp.k === 0 ? `<div class="ss-wlbl">Superseria · robisz na zmianę, przerwa po rundzie</div>` : ''}<article class="wex ${i === cur ? 'cur' : ''} ${all ? 'alldone' : ''}${sp ? ' ss' + (sp.k < sp.n - 1 ? ' ss-link' : '') : ''}" id="wex-${x.key}">
    <div class="wex-h"><button class="iconbtn plain" style="width:auto;height:auto;padding:0" data-act="exInfo" data-id="${esc(x.exId)}" aria-label="Technika: ${esc(ex.name)}">${thumb(x.exId)}</button>
      <div><button class="nm" data-act="exInfo" data-id="${esc(x.exId)}">${esc(ex.name)}</button><div class="meta">${doneN} z ${x.sets.length} serii${x.note ? ' · ' + esc(x.note) : ''}</div></div>
      ${manual && !isCur ? `<button class="btn sm" data-act="wOpenCard" data-i="${i}" data-wk="${x.key}">Zwiń</button>` : ''}<button class="iconbtn sm plain" data-act="wMenu" data-i="${i}" data-wk="${x.key}" aria-label="Opcje ćwiczenia" aria-expanded="${ui.wMenu === x.key}">${svg('more','i s')}</button></div>`;
  if (ui.wMenu === x.key) h += `<div class="row"><button class="btn sm" data-act="wMove" data-i="${i}" data-wk="${x.key}" data-dir="-1" ${!canMoveBlock(ACTIVE.ex, i, -1) ? 'disabled' : ''}>${svg('up','i s')}Wyżej</button><button class="btn sm" data-act="wMove" data-i="${i}" data-wk="${x.key}" data-dir="1" ${!canMoveBlock(ACTIVE.ex, i, 1) ? 'disabled' : ''}>${svg('down','i s')}Niżej</button><button class="btn sm" data-act="wSwap" data-i="${i}" data-wk="${x.key}">Zamień</button><button class="btn sm" data-act="wNoteOpen" data-i="${i}" data-wk="${x.key}">Notatka</button>${!all ? `<button class="btn sm" data-act="wSkip" data-i="${i}" data-wk="${x.key}">Pomiń</button>` : ''}${i < ACTIVE.ex.length - 1 ? `<button class="btn sm" data-act="wSS" data-i="${i}" data-wk="${x.key}">${x.ssNext ? 'Rozłącz superserię' : 'Superseria z następnym'}</button>` : ''}<span class="spacer"></span><button class="btn sm danger" data-act="wDelEx" data-i="${i}" data-wk="${x.key}">${svg('trash','i s')}Usuń</button></div>`;
  if (x.wnote != null && (ui.wNote === x.key || x.wnote)) h += `<textarea class="input wnote" maxlength="300" rows="2" data-bind="wnote" data-i="${i}" data-wk="${x.key}" placeholder="Notatka do tego ćwiczenia, np. ustawienie siedziska 4" aria-label="Notatka do ćwiczenia">${esc(x.wnote)}</textarea>`;
  const rec = last ? recordFor(x.exId, x.mode) : null;
  if (last) h += `<div class="last">Ostatni trening: ${fmtDate(last.date)}${rec ? ` · rekord: <b>${esc(recText(rec, x.mode, isBW(x.exId)))}</b>` : ''}${last.sets.length < whole.sets.length ? ` · wszystkie serie: ${esc(whole.sets.map(q => setShort(q, whole.mode, isBW(x.exId))).join(', '))}` : ''}${whole.note ? ` · <i>„${esc(whole.note)}”</i>` : ''}</div>`;
  h += progHint(x, i, last);
  h += `<div class="sets"><div class="srow head"><span>#</span><span>${last ? 'Cel · ostatnio' : 'Cel'}</span><span>${kgLabel(x.exId, 'kg')}</span><span>${t ? 'Sek.' : 'Powt.'}</span><span></span></div>`;
  let wn = 0;   // F2: numer serii roboczej (rozgrzewki mają „R” i nie zajmują numeru)
  x.sets.forEach((s, j) => {
    const f = t ? 'sec' : 'reps'; const running = W && W.i === i && W.j === j; const warm = isWarm(s); if (!warm) wn++;
    const Nm = warm ? 'Rozgrzewka' : 'Seria ' + wn;
    let btn;
    if (s.done) btn = `<button class="chk" data-act="toggleSet" data-i="${i}" data-wk="${x.key}" data-j="${j}" aria-pressed="true" aria-label="${Nm} zrobiona, cofnij">${svg('check')}</button>`;
    else if (t) btn = running ? `<button class="chk run" data-act="stopWork" aria-label="Zatrzymaj serię">${svg('stop')}</button>` : `<button class="chk" data-act="startWork" data-i="${i}" data-wk="${x.key}" data-j="${j}" aria-label="${warm ? 'Start rozgrzewki' : 'Start serii ' + wn}">${svg('play')}</button>`;
    else btn = `<button class="chk" data-act="toggleSet" data-i="${i}" data-wk="${x.key}" data-j="${j}" aria-pressed="false" aria-label="${warm ? 'Odhacz rozgrzewkę' : 'Odhacz serię ' + wn}">${svg('check')}</button>`;
    const pv = last && !warm && last.sets[wn - 1], prevTxt = pv ? (last.mode === 'time' ? fmtN(pv.sec) + ' s' : (pv.kg ? fmtN(pv.kg) + '×' : '') + (pv.reps ?? 0)) : '';
    const sub = s.done && s.rir != null ? 'zapas ' + rirTxt(s.rir) : prevTxt ? 'ost. ' + prevTxt : '';
    h += `<div class="srow ${s.done ? 'done' : ''}${warm ? ' warm' : ''}"><button class="wu-btn n" data-act="wWarm" data-i="${i}" data-wk="${x.key}" data-j="${j}" aria-pressed="${warm}" aria-label="${Nm}: ${warm ? 'rozgrzewkowa, stuknij, żeby zmienić na roboczą' : 'stuknij, żeby oznaczyć jako rozgrzewkową'}">${warm ? '<span class="wu-tag">R</span>' : wn}</button><span class="tgt"><span>${esc(tgtText(x, s))}</span>${sub ? `<small>${esc(sub)}</small>` : ''}</span>
      <input id="w-${x.key}-${j}-kg" inputmode="decimal" data-bind="wset" data-i="${i}" data-wk="${x.key}" data-j="${j}" data-f="kg" value="${esc(fmtN(s.kg))}" placeholder="–" aria-label="${Nm}: ciężar w kg">
      <input id="w-${x.key}-${j}-${f}" inputmode="numeric" data-bind="wset" data-i="${i}" data-wk="${x.key}" data-j="${j}" data-f="${f}" value="${esc(s[f] ?? '')}" placeholder="${t ? 's' : 'powt.'}" aria-label="${Nm}: ${t ? 'czas w sekundach' : 'powtórzenia'}">
      ${btn}</div>`;
  });
  h += `</div>`;
  // szybka zmiana najbliższej niezrobionej serii (przechodzi na kolejne)
  const nj = nextWorkSet(x);   // F2: szybka zmiana dotyczy tylko serii roboczych
  if (nj >= 0){ const ns = x.sets[nj], f2 = t ? 'sec' : 'reps', v2 = ns[f2] ?? (t ? ns.tSec : ns.tReps), nn = workCount(x.sets.slice(0, nj)) + 1;
    h += `<div class="qstep"><span class="qn">Szybka zmiana · seria ${nn}${x.sets.slice(nj + 1).some(q => !q.done && !isWarm(q)) ? ' i dalsze' : ''}</span><span class="stepper">kg<button class="iconbtn sm" data-act="wStep" data-i="${i}" data-wk="${x.key}" data-f="kg" data-d="-1" aria-label="Mniej kg">−</button><b data-qf="kg">${ns.kg != null ? fmtN(ns.kg) : '–'}</b><button class="iconbtn sm" data-act="wStep" data-i="${i}" data-wk="${x.key}" data-f="kg" data-d="1" aria-label="Więcej kg">+</button></span>
      <span class="stepper">${t ? 's' : 'powt.'}<button class="iconbtn sm" data-act="wStep" data-i="${i}" data-wk="${x.key}" data-f="${f2}" data-d="-1" aria-label="${t ? 'Krócej' : 'Mniej powtórzeń'}">−</button><b data-qf="${f2}">${v2 != null ? v2 : '–'}</b><button class="iconbtn sm" data-act="wStep" data-i="${i}" data-wk="${x.key}" data-f="${f2}" data-d="1" aria-label="${t ? 'Dłużej' : 'Więcej powtórzeń'}">+</button></span></div>`; }
  h += `${platesHTML(i)}<div class="wex-f"><button class="btn sm" data-act="wAddSet" data-i="${i}" data-wk="${x.key}">${svg('plus','i s')}Seria</button><button class="btn sm" data-act="wDelSet" data-i="${i}" data-wk="${x.key}" ${x.sets.length > 1 ? '' : 'disabled'}>Usuń serię</button>
    <span class="stepper">Przerwa<button class="iconbtn sm" data-act="wRest" data-i="${i}" data-wk="${x.key}" data-d="-15" aria-label="Krótsza przerwa">−</button><b>${fmtRest(ssRest(ACTIVE.ex, i))}</b><button class="iconbtn sm" data-act="wRest" data-i="${i}" data-wk="${x.key}" data-d="15" aria-label="Dłuższa przerwa">+</button></span></div></article>`;
  return h;
}
function renderWorkout(){
  const el = $('#workout');
  if (!ACTIVE || !ui.showWorkout){ el.hidden = true; el.innerHTML = ''; lockBody(); return; }
  const moved = floatDone(); if (moved) saveActive();
  const top = el.scrollTop; const cur = curIndex();
  el.hidden = false;
  const P = woProgress();
  el.innerHTML = `<div class="wo-h"><div class="wrap"><button class="iconbtn" data-act="minWorkout" aria-label="Zwiń trening">${svg('min')}</button>
      <div class="wo-t"><b>${esc(ACTIVE.dayName)}</b><span>${esc(ACTIVE.planName)} · <span data-elapsed>${fmtClock(woElapsed())}</span></span>
        <span class="wo-p">${P.tot ? (P.done >= P.tot ? `Wszystkie ${P.tot} ${pl(P.tot, 'seria', 'serie', 'serii')} zrobione` : `${P.done}/${P.tot} serii · ~${fmtMin(P.min)}`) : ''}</span></div>
      <button class="btn primary sm" data-act="finishOpen">Zakończ</button></div><i class="wo-bar" style="width:${P.tot ? Math.round(P.done / P.tot * 100) : 0}%" aria-hidden="true"></i></div>
    <div class="wrap wo-list stack">${ACTIVE.ex.map((x, i) => wCard(x, i, cur, cur >= 0 ? ssRange(ACTIVE.ex, cur) : null)).join('') || '<p class="muted">Brak ćwiczeń. Dodaj pierwsze poniżej.</p>'}</div>
    <div class="wrap wo-end"><button class="btn block" data-act="wAddEx">${svg('plus','i s')}Dodaj ćwiczenie</button></div>
    <div class="tbar idle" id="tbar"><div id="tb-rirbox">${rirBarHTML()}</div><div class="wrap"><div><div class="tb-lbl" id="tb-lbl"></div><div class="tb-time" id="tb-time">0:00</div></div><div class="tb-btns" id="tb-btns"></div><div class="tb-prog"><i id="tb-fill"></i></div></div></div>`;
  el.scrollTop = top; tbState = ''; updateTimer(); lockBody();
  if (ui.ssJump){ const c = $('#wex-' + ui.ssJump); ui.ssJump = null; if (c) c.scrollIntoView({behavior:reduced ? 'auto' : 'smooth', block:'start'}); }
  else if (moved && cur >= 0){ const c = $('#wex-' + ACTIVE.ex[cur].key); if (c) c.scrollIntoView({behavior:reduced ? 'auto' : 'smooth', block:'start'}); }   // zrobione poszły na górę: pokaż bieżące
}
let tbState = '';
function updateTimer(){
  const bar = $('#tbar'); if (!bar || !ACTIVE) return;
  const T = ACTIVE.timer; const now = Date.now();
  let state, label, time, frac = 0;
  if (!T){ state = 'idle'; label = 'Przerwa ruszy po serii'; time = '0:00'; if (!S.settings.autoRest) label = 'Przerwa: uruchom ręcznie'; }
  else {
    const rem = (T.endsAt - now) / 1000;
    // praca: bez nazwy ćwiczenia w napisie, bo długa nazwa ucinała pasek (E5-03)
    if (T.kind === 'work'){
      if (rem > 0){ state = 'work'; label = 'Seria w toku'; time = fmtClock(Math.ceil(rem)); frac = 1 - rem / T.total; }
      else { state = 'goal'; label = 'Cel osiągnięty!'; time = fmtClock(Math.min(LIM.sec, Math.floor(T.total - rem))); frac = 1; }   // F3: po celu zegar liczy dalej w górę
    }
    else if (rem > 0){ state = rem <= 10 ? 'soon' : 'rest'; label = T.late ? 'Przerwa · minęło ' + fmtClock(T.total - rem) : T.label; time = fmtClock(Math.ceil(rem)); frac = 1 - rem / T.total; }
    else { state = 'over'; label = 'Koniec przerwy!'; time = '+' + fmtClock(-rem); frac = 1; }
  }
  bar.className = 'tbar ' + state + ((state === 'over' || state === 'goal') && Date.now() - (ui.flashAt || 0) < 3000 ? ' flash' : '');
  $('#tb-lbl').textContent = label; $('#tb-time').textContent = time; $('#tb-fill').style.width = Math.min(100, Math.max(0, frac * 100)) + '%';
  const cat = state === 'soon' ? 'rest' : state === 'goal' ? 'work' : state;
  if (cat !== tbState){
    tbState = cat;
    $('#tb-btns').innerHTML = cat === 'idle' ? `<button class="tbtn main" data-act="tbStart">Start przerwy</button>`
      : cat === 'rest' ? `<button class="tbtn" data-act="tbAdj" data-d="-15" aria-label="Skróć o 15 sekund">−15</button><button class="tbtn" data-act="tbAdj" data-d="15" aria-label="Wydłuż o 15 sekund">+15</button><button class="tbtn main" data-act="tbSkip">Pomiń</button>`
      : cat === 'work' ? `<button class="tbtn main" data-act="stopWork">Zakończ serię</button>`
      : `<button class="tbtn main" data-act="tbSkip">OK</button>`;
  }
}
// F3 (E3-17): seria na czas po celu liczy dalej do stuknięcia „Zakończ serię” (zapis = faktyczny czas, najwyżej LIM.sec). Bez stuknięcia przez
// WORK_GRACE_MS po celu kończy się sama z czasem docelowym, a przerwa liczy się od końca celu (jak przy zablokowanym ekranie). Czas z zegara (Date.now), nie z licznika tyknięć.
const WORK_GRACE_MS = 60e3;
function workGoalHit(T){ T.hit = true; alarm(); ui.flashAt = Date.now(); saveActive(); }   // sygnał raz; `hit` zapisuje się w treningu, więc po odświeżeniu nie powtarza się
// `from` = od kiedy liczyć (E5-05): przerwa po serii na czas liczy się od planowanego końca serii, nie od chwili, gdy telefon znów działa;
// późniejszy start (>3 s wstecz) = `late`: pasek pokazuje, ile przerwy już minęło, a skończona przerwa od razu jest w stanie „koniec” (bez drugiego sygnału)
function startTimer(kind, sec, label, focus, extra={}, from=Date.now()){
  if (!(sec > 0)){ ACTIVE.timer = null; return; }
  const now = Date.now(), endsAt = from + sec * 1000;
  ACTIVE.timer = {kind, total:sec, endsAt, label, focus, fired:endsAt <= now && from < now - 3000, ...(from < now - 3000 ? {late:true} : {}), ...extra};
}
function nextUndone(after){ let k = ACTIVE.ex.findIndex((x, n) => n > after && exOpen(x)); if (k < 0) k = ACTIVE.ex.findIndex(x => exOpen(x)); return k; }
function afterSetDone(i, at){
  const x = ACTIVE.ex[i], now = at || Date.now(); ACTIVE.focusKey = null;
  const rest = (sec, label, focus) => startTimer('rest', sec, label, focus, {}, now);   // od `at` (planowany koniec serii na czas), nie od teraz
  ACTIVE.rirAsk = null;   // następna seria (także na czas) zamyka pytanie o zapas; po serii z powtórzeniami toggleSet ustawia je od nowa
  if (x.firstAt == null) x.firstAt = now;   // kolejność ćwiczeń w zapisie = kolejność pierwszej odhaczonej serii
  const gap = now - activeLast(); if (gap > STALE_MS) ACTIVE.idle = (ACTIVE.idle || 0) + gap;   // przerwy dłuższe niż 2 h nie wliczają się do czasu treningu
  ACTIVE.lastSetAt = now;
  if (ui.wOpen && !exOpen(x)) delete ui.wOpen[x.key];
  const sp = ssPos(ACTIVE.ex, i);
  if (sp){   // superseria: następne ćwiczenie z grupy bez przerwy, przerwa dopiero po całej rundzie
    const round = x.sets.filter(s => s.done).length;
    for (let d = 1; d < sp.n; d++){
      const k = sp.a + (i - sp.a + d) % sp.n, y = ACTIVE.ex[k];
      if (y.sets.filter(s => s.done).length < round && exOpen(y)){ ACTIVE.timer = null; ACTIVE.focusKey = y.key; ui.ssJump = y.key; toast('Superseria · teraz: ' + getEx(y.exId).name); return; }
    }
    const first = [...Array(sp.n).keys()].map(d => sp.a + d).find(k => exOpen(ACTIVE.ex[k]));
    if (first != null){ if (S.settings.autoRest) rest(ssRest(ACTIVE.ex, i), 'Przerwa', first); else { ACTIVE.timer = null; ACTIVE.focusKey = ACTIVE.ex[first].key; } return; }
    const k = nextUndone(sp.b);
    if (k < 0 || (k >= sp.a && k <= sp.b)){ ACTIVE.timer = null; allDoneAsk(); return; }
    if (S.settings.autoRest) rest(ssRest(ACTIVE.ex, i, 'restAfter'), 'Przerwa', k); else ACTIVE.timer = null;
    return;
  }
  if (x.sets.some(s => !s.done)){ if (S.settings.autoRest) rest(x.rest, 'Przerwa', i); else ACTIVE.timer = null; return; }
  const k = nextUndone(i);
  if (k < 0){ ACTIVE.timer = null; allDoneAsk(); return; }
  if (S.settings.autoRest) rest(x.restAfter, 'Przerwa', k); else ACTIVE.timer = null;
}
// wszystkie serie odhaczone: od razu pytamy o zakończenie (arkusz „Zakończ trening”; zamknięcie go = trenujesz dalej)
function allDoneAsk(){
  if (!ui.showWorkout || topSheet()){ toast('Wszystkie serie zrobione. Zakończ trening, żeby go zapisać.'); return; }
  setTimeout(() => { if (ACTIVE && ui.showWorkout && !topSheet()) openSheet({type:'finish', upd:false, auto:true}); }, 0);
}
let AC = null;
// iOS: kontekst audio startuje w stanie „suspended” i po zablokowaniu ekranu / zmianie karty bywa „interrupted”; wznawiamy go przy każdym stuknięciu
// i po powrocie do karty (E1-13). Dźwięk i tak milknie przy wyciszonym telefonie i zablokowanym ekranie (patrz zdanie w Ustawieniach).
function audioUnlock(){ try { if (AC && AC.state === 'closed') AC = null; AC = AC || new (window.AudioContext || window.webkitAudioContext)(); if (AC.state !== 'running') AC.resume(); } catch {} }
document.addEventListener('pointerdown', audioUnlock, {capture:true, passive:true});
function alarm(){
  try { navigator.vibrate && navigator.vibrate([250, 120, 250]); } catch {}
  if (!S.settings.sound || !AC) return;
  try {
    if (AC.state !== 'running') AC.resume();
    const t0 = AC.currentTime;
    for (let k = 0; k < 3; k++){
      const o = AC.createOscillator(), g = AC.createGain(), at = t0 + k * 0.3;
      o.type = 'sine'; o.frequency.value = k === 2 ? 1320 : 880;
      g.gain.setValueAtTime(0.0001, at); g.gain.exponentialRampToValueAtTime(0.45, at + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, at + 0.24);
      o.connect(g).connect(AC.destination); o.start(at); o.stop(at + 0.26);
    }
  } catch {}
}
function onTimerEnd(T){
  if (T.kind !== 'work'){ alarm(); ui.flashAt = Date.now(); }   // błysk paska i duży napis (E1-13); serii na czas sygnał dał `workGoalHit` przy celu
  if (T.kind === 'work'){   // minęło okno po celu bez stuknięcia: zapis = czas docelowy, przerwa od końca celu
    const s = ACTIVE.ex[T.i]?.sets[T.j];
    if (!s){ ACTIVE.timer = null; saveActive(); renderWorkout(); return; }
    s.sec = T.total; s.done = true;
    afterSetDone(T.i, T.endsAt); saveActive(); renderWorkout(); return;
  }
  saveActive();
  const typing = document.activeElement && document.activeElement.tagName === 'INPUT';
  if (ui.showWorkout && !typing){ const x = ACTIVE.ex[T.focus]; const c = x && $('#wex-' + x.key); if (c) c.scrollIntoView({behavior:reduced ? 'auto' : 'smooth', block:'start'}); }
}
// trening bez żadnej serii od 2 godzin uznajemy za zapomniany: pytamy o zakończenie (raz na każdą przerwę w aktywności)
const STALE_MS = 2 * 3600e3;
const activeLast = () => ACTIVE ? (ACTIVE.lastSetAt || ACTIVE.startedAt) : 0;
const isStale = () => !!ACTIVE && Date.now() - activeLast() > STALE_MS;
// wznowienie po ponad 2 h bez serii: pytamy, czy dokończyć tamten trening, czy zapisać go i zacząć nowy (do czasu odpowiedzi akcja nie rusza)
let RESUME_PASS = false;
function resumeAsk(again){
  if (RESUME_PASS || !isStale()) return false;
  const cur = ACTIVE.id, p = planById(ACTIVE.planId), name = ACTIVE.dayName;
  const h = Math.floor((Date.now() - activeLast()) / 3600e3);
  openSheet({type:'confirm', title:'Wznowić tamten trening?', danger:false,
    text:`Od ostatniej serii w treningu „${name}” minęło ponad ${h} godz. Dokończyć tamten trening (przerwa nie wliczy się do jego czasu) czy zapisać go w historii i zacząć nowy?`,
    ok:'Dokończ tamten', run:() => { if (!ACTIVE || ACTIVE.id !== cur) return; RESUME_PASS = true; try { again(); } finally { RESUME_PASS = false; } },
    ok2:'Zapisz tamten i zacznij nowy', run2:() => {
      if (!ACTIVE || ACTIVE.id !== cur) return;
      const sess = buildSession(); if (sess.ex.length) saveSession(sess);
      if (p && p.items.length){ ACTIVE = null; startWorkoutFrom(p); toast('Tamten trening zapisano w historii. Zaczynasz nowy.'); }
      else { endWorkout(); toast('Tamten trening zapisano w historii.'); } }});
  return true;
}
function staleCheck(){
  if (!isStale() || ui.staleAsked === activeLast() || topSheet() || (FIRE && !FOLDER)) return;
  ui.staleAsked = activeLast(); render(); openSheet({type:'finish', upd:false, stale:true});
}
function tick(){
  if (!ACTIVE) return;
  staleCheck();
  const el = fmtClock(woElapsed());
  $$('[data-elapsed]').forEach(e => { e.textContent = el; });
  const T = ACTIVE.timer;
  if (T && !T.fired){
    const now = Date.now();
    if (T.kind === 'work'){
      if (now >= T.endsAt && !T.hit) workGoalHit(T);
      if (now >= T.endsAt + WORK_GRACE_MS){ T.fired = true; onTimerEnd(T); }
    } else if (now >= T.endsAt){ T.fired = true; onTimerEnd(T); }
  }
  if (ui.showWorkout) updateTimer();
}
setInterval(tick, 250);
let wake = null;
async function requestWake(){ try { if ('wakeLock' in navigator && !wake){ wake = await navigator.wakeLock.request('screen'); wake.addEventListener('release', () => { wake = null; }); } } catch {} }
function releaseWake(){ try { wake && wake.release(); } catch {} wake = null; }
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') flushActive(); if (document.visibilityState === 'visible'){ if (ACTIVE && ui.showWorkout){ requestWake(); audioUnlock(); } tick(); } });

// E3-03: trening startuje z ciężaru z ostatniego treningu ćwiczenia; ciężar w planie to wartość na pierwszy raz.
// Plan wygrywa, gdy ciężar wpisano w nim ręcznie (it.kgAt) później niż ten trening. Plan z mniejszą liczbą serii w historii: dalsze serie biorą
// ostatnią z tamtego treningu, a gdy plan nie ma ciężaru – zostają puste (przenoszenie seria po serii jak dotąd).
// F2: seria rozgrzewkowa zawsze startuje z ciężaru z planu (historia ma tylko serie robocze); serie robocze liczą swój numer bez rozgrzewek.
function startKg(it, j, last){
  const pk = it.sets[j].kg ?? null; if (!last || isWarm(it.sets[j])) return pk;
  if (pk != null && it.kgAt > Date.parse(last.date)) return pk;
  const wj = workCount(it.sets.slice(0, j)), prev = last.sets[wj] || (pk != null ? last.sets[last.sets.length - 1] : null);
  return (prev ? prev.kg ?? null : null) ?? pk;
}
function startWorkoutFrom(p){
  const name = p.name || 'Trening';
  ACTIVE = {id:uid(), folder:FOLDER ? FOLDER.id : null, planId:p.id, dayId:p.id, planName:name, dayName:name, startedAt:Date.now(), timer:null,
    ex:p.items.map(it => { const last = itemPick(p, it)(lastFor(it.exId)), fromPlan = !!last && it.kgAt > Date.parse(last.date) && workSets(it.sets).some(s => s.kg != null);
      return {key:uid(), itemId:it.id, exId:it.exId, mode:it.mode, ssNext:!!it.ssNext, ...(fromPlan ? {fromPlan} : {}), rest:it.rest ?? S.settings.restSet, restAfter:it.restAfter ?? S.settings.restEx, note:it.note || '', pn:it.sets.length,
      sets:it.sets.map((s, j) => ({pi:j, tReps:s.reps ?? null, ...(Number.isFinite(s.bReps) ? {tBase:s.bReps} : {}), tKg:s.kg ?? null, tSec:s.sec ?? null, reps:s.reps ?? null, sec:s.sec ?? null, kg:startKg(it, j, last), done:false, ...warmFlag(s)}))}; })};
  saveActive(); ui.showWorkout = true; ui.wMenu = null; audioUnlock(); requestWake(); render(); renderWorkout();
}
function newWorkoutEx(exId){
  const ex = getEx(exId); const t = ex.mode === 'time'; const last = matchView(lastFor(exId), {mode:t ? 'time' : 'reps', n:3, want:[]});
  return {key:uid(), itemId:null, exId, mode:t ? 'time' : 'reps', rest:defRest(exId), restAfter:S.settings.restEx, note:'',
    sets:Array.from({length:3}, (_, j) => ({tReps:null, tKg:null, tSec:null, reps:t ? null : (last && last.sets[j] ? last.sets[j].reps ?? 10 : 10), sec:t ? 30 : null, kg:last && last.sets[j] ? last.sets[j].kg ?? null : null, done:false}))};
}
function buildSession(){
  // kolejność w zapisie = kolejność pierwszej odhaczonej serii (firstAt); starsze treningi w toku bez firstAt zostają w kolejności listy
  const ord = ACTIVE.ex.map((x, k) => ({x, k})).sort((a, b) => (a.x.firstAt ?? Infinity) - (b.x.firstAt ?? Infinity) || a.k - b.k).map(o => o.x);
  // n = liczba serii roboczych ćwiczenia w tym treningu (także niezrobionych, bez rozgrzewek): podpowiedź progresji odróżnia przerwany trening od kompletu
  const ex = ord.map(x => ({exId:x.exId, name:getEx(x.exId).name, mode:x.mode, ...(x.wnote ? {note:x.wnote} : {}), ...(x.mode !== 'time' && !x.skip ? {n:workCount(x.sets)} : {}),
    sets:x.sets.filter(s => s.done).map(s => x.mode === 'time' ? {sec:Math.round(s.sec ?? 0), kg:s.kg || null, ...warmFlag(s)} : {reps:Math.round(s.reps ?? 0), kg:s.kg || null, ...(s.rir != null && !isWarm(s) ? {rir:s.rir} : {}), ...warmFlag(s)})})).filter(x => x.sets.length);
  // zawieszony trening: czas liczony do ostatniej serii, a nie do chwili zapisania (np. kilka dni później)
  const end = isStale() ? (ACTIVE.lastSetAt || ACTIVE.startedAt + STALE_MS) : Date.now();
  return {id:ACTIVE.id, date:new Date(ACTIVE.startedAt).toISOString(), dur:Math.max(0, Math.round((end - ACTIVE.startedAt - (ACTIVE.idle || 0)) / 1000)),
    planId:ACTIVE.planId || null, planName:ACTIVE.planName || '', dayId:ACTIVE.dayId || null, dayName:ACTIVE.dayName || 'Trening', ex};
}
function endWorkout(){ const fid = ACTIVE && (ACTIVE.folder || FOLDER?.id); ACTIVE = null; saveActive(); dropRemoteActive(fid); ui.showWorkout = false; releaseWake(); clearSheets(); renderSheet(); render(); }

/* Przywracanie z kopii: tekst z pola albo z wybranego pliku (kopia z pliku może zaczynać się znacznikiem BOM). */
function importFrom(text){
  let d; try { d = JSON.parse(String(text || '').replace(/^\ufeff/, '')); } catch { toast('To nie wygląda na kopię danych z tej aplikacji.'); return; }
  if (!d || d.app !== 'dziennik-silowni' || !d.state){ toast('To nie wygląda na kopię danych z tej aplikacji.'); return; }
  if (d.diet && !dietCanEdit()) return;
  const clean = importSanitize(d.state, d.sessions);   // kopia to dane z zewnątrz: czyścimy ją przed użyciem
  confirmBox('Przywrócić dane z kopii?', 'Plany, własne ćwiczenia i ustawienia zostaną zastąpione kopią. Treningi, dni diety, „Moje produkty”, gotowe posiłki i pomiary masy ciała z kopii zostaną dodane do obecnych (istniejące zostają). Cele diety (zwykłe i treningowe, także cel wody) oraz profil kalkulatora zostaną zastąpione, jeśli kopia je ma. Woda i odhaczone suplementy w dniach oraz lista suplementów z kopii zostaną dodane (istniejąca woda w dniu zostaje).', 'Przywróć', async () => {
    if (ui.restoring){ toast('Przywracanie już trwa.'); return; }
    ui.restoring = true;
    const fid0 = FOLDER ? FOLDER.id : null, same = () => (FOLDER ? FOLDER.id : null) === fid0;   // przywracamy na to konto, które było otwarte przy potwierdzeniu
    try {
      // konto w bazie: treningi, które już są, wyznaczamy ze WSZYSTKICH treningów w bazie (pamięć aplikacji ma tylko SESS_LIMIT najnowszych), żeby nie nadpisać starszych
      let have = null;
      if (fireOn()){ toast('Sprawdzam, co już jest na koncie…', 60000); try { have = new Set((await bkSessions(fid0)).map(s => s.id)); } catch {} }
      if (!same()){ toast('Zmieniono konto w trakcie przywracania. Nic nie przywrócono.'); return; }
      S = clean.state; S.plans.forEach(p => { delete p.share; }); commit();   // kody udostępnień zostają przy oryginałach
      if (!have) have = new Set(SESS.map(s => s.id));
      const sessNew = sortSess(clean.sessions.filter(s => !have.has(s.id)));
      await saveSessions(sessNew, (n, total) => { if (total > 1) toast(`Przywracam treningi… ${n} z ${total}`, 60000); });   // E6-06: lista raz, do bazy paczkami, ze znakiem życia
    } finally { ui.restoring = false; }
    if (!same()){ toast('Zmieniono konto w trakcie przywracania. Plany i treningi trafiły na poprzednie konto, diety z kopii nie przywrócono.', 8000); return; }   // dieta idzie tylko na konto, na którym zaczęto
    // dieta: stare kopie jej nie mają (wtedy zostaje obecna); „Moje produkty” łączymy (obecny produkt o tym samym id wygrywa)
    if (d.diet){
      const inc = normalizeDiet(d.diet), have = new Set(DIET.mine.map(p => p.id)), add = [];
      for (const p of inc.mine) if (!have.has(p.id)){ DIET.mine.push(p); add.push(p.id); }
      const g = inc.goals, anyGoal = !!(g.k || g.b || g.w || g.t);
      if (anyGoal) DIET.goals = g;
      const addM = Array.isArray(d.diet.meals) ? cleanMeals(d.diet.meals).filter(x => !DIET.meals.some(y => y.id === x.id)).slice(0, MEAL_MAX - DIET.meals.length) : [];
      DIET.meals.push(...addM); syncMeals();
      const addW = Object.keys(inc.wt).filter(k => !(k in DIET.wt));   // pomiary masy: brakujące dni dochodzą, istniejące zostają
      for (const k of addW) DIET.wt[k] = inc.wt[k];
      const tg = inc.goalsT, anyT = !!(tg.k || tg.b || tg.w || tg.t); if (anyT) DIET.goalsT = tg;   // cele treningowe: zastępowane tylko, gdy kopia je ma
      const profIn = !!inc.prof; if (profIn) DIET.prof = inc.prof;   // profil kalkulatora: zastępowany tylko, gdy kopia go ma
      const addT = Object.keys(inc.tpl).filter(id => !(id in DIET.tpl)).slice(0, TPL_MAX - Object.keys(DIET.tpl).length);   // gotowe posiłki: brakujące dochodzą, istniejące zostają
      for (const id of addT) DIET.tpl[id] = inc.tpl[id];
      const wgIn = inc.wg != null; if (wgIn) DIET.wg = inc.wg;   // cel wody: zastępowany tylko, gdy kopia go ma
      const addS = Object.keys(inc.sup).filter(id => !(id in DIET.sup)).slice(0, SUP_MAX - Object.keys(DIET.sup).length);   // suplementy: brakujące dochodzą (do 20)
      for (const id of addS) DIET.sup[id] = inc.sup[id];
      persistDiet({put:add, goals:anyGoal, meals:addM.length > 0, wtPut:addW, prof:profIn, goalsT:anyT, tplPut:addT, wg:wgIn, supPut:addS});
    }
    if (d.dietDays && typeof d.dietDays === 'object'){   // dni scalane po wpisach: brakujące dochodzą, istniejące zostają
      const inc = normalizeDays(d.dietDays);
      for (const k of Object.keys(inc)){
        const day = dayW(k), have = new Set(Object.values(day.meals).flat().map(x => x.id)), add = [];
        for (const m of Object.keys(inc[k].meals)) for (const x of inc[k].meals[m]) if (!have.has(x.id)){ (day.meals[m] ||= []).push(x); add.push(x.id); }
        const tr = typeof day.tr !== 'boolean' && typeof inc[k].tr === 'boolean' ? inc[k].tr : undefined;   // ręczny znacznik dnia: dochodzi tylko, gdy obecny dzień go nie ma
        if (tr !== undefined) day.tr = tr;
        const x = {};
        if (!day.wa && inc[k].wa){ day.wa = inc[k].wa; x.wa = day.wa; }   // woda: zostaje obecna wartość, inaczej z kopii
        if (k < dietToday() && !day.cel && inc[k].cel){ day.cel = inc[k].cel; x.cel = clone(day.cel); }   // cel minionego dnia z kopii
        const spAdd = Object.keys(inc[k].sp || {}).filter(id => !(day.sp && day.sp[id]));   // suplementy: suma odhaczeń
        if (spAdd.length){ day.sp = {...(day.sp || {})}; x.sp = {}; for (const id of spAdd){ day.sp[id] = true; x.sp[id] = true; } }
        if (add.length || tr !== undefined || Object.keys(x).length){ for (const m of Object.keys(day.meals)) day.meals[m].sort((a, b) => a.o - b.o); persistDay(k, add, [], tr, Object.keys(x).length ? x : undefined); }
      }
    }
    if (d.diet || d.dietDays) restampGoals();   // dziś i dni do przodu: cel taki, jaki obowiązuje po przywróceniu
    clearSheets(); renderSheet(); render();
    toast(clean.skipped ? `Przywrócono dane. Pominięto ${clean.skipped} ${pl(clean.skipped, 'uszkodzoną pozycję', 'uszkodzone pozycje', 'uszkodzonych pozycji')}.` : 'Przywrócono dane.');
  }, false);

}

