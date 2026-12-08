/* ---------- tempo progresu i zastój ----------
   Miara: z ciężarem – szacowane maksimum (1RM), a gdy w ostatnich E1_RECENT treningach nie ma serii do 12 powt. – najcięższa seria (ciężar, potem powtórzenia);
   masa ciała z dodatkowym obciążeniem – tak samo najcięższa seria; bez ciężaru – najwięcej powt. w serii; na czas – najdłuższa seria. */
const PROG_RANGES = [['3m', '3 mies.', 3], ['6m', '6 mies.', 6], ['1r', 'Rok', 12], ['all', 'Wszystko', 0]];
const fmtSpan = days => days < 14 ? `${days} ${pl(days, 'dzień', 'dni', 'dni')}` : days < 60 ? `${Math.round(days / 7)} tyg.` : `${Math.round(days / 30.4)} mies.`;
const E1_RECENT = 3;
const STALL_N = 5, STALL_DAYS = 28;   // E3-08: alarm zastoju dopiero po tylu treningach i dniach bez poprawy
const daysBetween = (a, b) => Math.round((new Date(b) - new Date(a)) / 864e5);
function progTempo(pr, prR, time, weighted){
  const bw = !time && !!pr[0].bw, added = bw && pr.some(p => p.bestKg > 0);
  const est = weighted && pr.slice(-E1_RECENT).some(p => p.e1 > 0);
  const top = added || (weighted && !est);
  const val = p => time ? p.best : est ? (p.e1 ? half(p.e1) : null) : top ? p.bestKg : p.maxReps;
  const better = (a, b) => top ? recBetter({kg:a.bestKg, reps:a.bestReps}, {kg:b.bestKg, reps:b.bestReps}, 'reps') : val(a) > val(b) + 1e-9;
  const unit = time ? 's' : weighted || added ? 'kg' : 'powt.';
  const setTxt = p => p.bestKg ? recText({kg:p.bestKg, reps:p.bestReps}, 'reps', bw) : `${p.bestReps} powt.${bw ? ' bez obciążenia' : ''}`;
  const show = p => top ? setTxt(p) : `${fmtN(val(p))} ${unit}`;
  const sgn = v => (v > 0 ? '+' : v < 0 ? '−' : '') + fmtN(Math.abs(v));
  const lines = [];
  // tempo w wybranym okresie: pierwszy trening okresu vs lepszy z dwóch ostatnich (mniej szumu niż sam ostatni)
  const R = est ? prR.filter(p => p.e1 > 0) : prR;
  if (R.length >= 2){
    const A = R[0], B = R.slice(Math.max(1, R.length - 2)).reduce((m, p) => better(p, m) ? p : m);
    const days = Math.max(1, daysBetween(A.date, R[R.length - 1].date));
    const reps = top && Math.abs(B.bestKg - A.bestKg) < 1e-9;   // ten sam ciężar: różnica w powtórzeniach
    const d = Math.round((reps ? B.bestReps - A.bestReps : val(B) - val(A)) * 10) / 10, u = reps ? 'powt.' : unit;
    const what = time ? 'w najdłuższej serii' : est ? 'szacowanego maksimum'
      : reps ? (A.bestKg ? `w serii przy ${bw ? '+' : ''}${fmtN(A.bestKg)} kg` : 'w najlepszej serii')
      : added ? 'dodatkowego obciążenia' : top ? 'w najcięższej serii' : 'w najlepszej serii';
    const rate = days >= 28 && d ? ` (ok. ${sgn(Math.round(d / days * 30.4 * 10) / 10)} ${u}/mies.)` : '';
    const fromTo = !d ? '' : top ? ` · z ${setTxt(A)} do ${setTxt(B)}` : ` · z ${fmtN(val(A))} do ${fmtN(val(B))} ${u}`;
    lines.push(`<p><b class="${d > 0 ? 'tp-up' : d < 0 ? 'tp-down' : ''}">${d ? sgn(d) + ' ' + u : 'Bez zmian'}</b> ${what} w ${fmtSpan(days)}${fromTo}${rate}</p>`);
  }
  // zastój (liczony na całej historii): poprawa to rekord miary, największy dotąd ciężar albo większa niż od ostatniego rekordu suma powtórzeń
  // przy tym samym najcięższym ciężarze (rozgrzewka się nie liczy)
  let best = null, imp = 0, recAt = -1, maxKg = 0, sums = new Map();
  pr.forEach((p, i) => {
    if (val(p) != null && (!best || better(p, best))){ if (best) recAt = i; best = p; imp = i; sums = new Map(); }
    else if (!time){
      const prev = sums.get(p.bestKg);
      if (prev != null && p.topSum > prev) imp = i;
      if (p.bestKg > maxKg + 1e-9) imp = i;   // cięższe niż kiedykolwiek (rekord ciężaru), choć szacunek nie rośnie
    }
    if (!time){ sums.set(p.bestKg, Math.max(sums.get(p.bestKg) || 0, p.topSum)); maxKg = Math.max(maxKg, p.bestKg); }
  });
  const last = pr.length - 1, since = last - imp;
  const stall = since >= STALL_N && daysBetween(pr[imp].date, pr[last].date) >= STALL_DAYS;
  if (stall){
    const tip = time ? 'Spróbuj dodać serię albo wydłużać czas o 5 s co trening.'
      : weighted || added ? 'Spróbuj dokładać powtórzenie przy tym samym ciężarze, zmienić zakres powtórzeń albo zrobić lżejszy tydzień i wtedy wrócić do ciężaru.'
      : 'Spróbuj dodać serię, wolniej opuszczać albo przejść na trudniejszą wersję ćwiczenia.';
    lines.push(`<p><b class="tp-warn">Bez poprawy od ${since} ${pl(since, 'treningu', 'treningów', 'treningów')}</b> (ostatnia ${fmtDate(pr[imp].date, {day:'numeric', month:'short'})}). ${tip}</p>`);
  } else if (recAt === last){
    lines.push(`<p><b class="tp-up">Rekord na ostatnim treningu</b> · ${show(pr[last])}</p>`);
  }
  return lines.length ? `<section class="card tempo${stall ? ' stall' : ''}">${lines.join('')}</section>` : '';
}

/* ---------- wykresy (SVG rysowane do szerokości kontenera) ---------- */
const CHARTS = new Map(); let chartSeq = 0;
function chartCard(title, spec){ const id = 'c' + (++chartSeq); CHARTS.set(id, {...spec, title}); return `<section class="chart-card"><h3>${esc(title)}</h3><div class="chart" data-chart="${id}" role="img" aria-label="${esc(title)}"></div></section>`; }
function niceTicks(lo, hi, count){
  const span = hi - lo || 1; const raw = span / count; const mag = 10 ** Math.floor(Math.log10(raw)); const nr = raw / mag;
  const step = (nr < 1.5 ? 1 : nr < 3 ? 2 : nr < 7 ? 5 : 10) * mag;
  const a = Math.floor(lo / step) * step, b = Math.ceil(hi / step) * step; const out = [];
  for (let v = a; v <= b + step / 2; v += step) out.push(+v.toFixed(6));
  return out;
}
const fmtTick = v => Math.abs(v) >= 10000 ? fmtN(Math.round(v / 100) / 10) + ' tys.' : fmtN(v);
/* D3 (E2-16): słupki na osi dat. Gdy przy tej szerokości nie zmieściłyby się obok siebie, sumujemy je w tygodnie, miesiące, a przy wielu latach w kwartały lub lata.
   Dni liczymy z daty kalendarzowej (dayNum), więc zmiana czasu nie przesuwa słupków. */
const dayNum = d => Math.round(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 864e5);
const dayNumDate = n => { const u = new Date(n * 864e5); return new Date(u.getUTCFullYear(), u.getUTCMonth(), u.getUTCDate()); };
const BAR_UNITS = {day:'w dniu', week:'w tygodniu', month:'w miesiącu', quarter:'w kwartale', year:'w roku'};
const BAR_START = {day:d => d, week:d => weekStart(d), month:d => new Date(d.getFullYear(), d.getMonth(), 1),
  quarter:d => new Date(d.getFullYear(), d.getMonth() - d.getMonth() % 3, 1), year:d => new Date(d.getFullYear(), 0, 1)};
const BAR_GAP = 1.5, BAR_MIN = 2.5, BAR_MAX = 24;   // piksele
function barLabel(unit, t){
  const d = dayNumDate(t);
  return unit === 'week' ? 'tydzień od ' + fmtDate(d, {day:'numeric', month:'short', year:'numeric'}) : unit === 'month' ? fmtDate(d, {month:'long', year:'numeric'})
    : unit === 'quarter' ? `${['I', 'II', 'III', 'IV'][d.getMonth() / 3]} kwartał ${d.getFullYear()}` : String(d.getFullYear());
}
function barGroups(pts, iw){
  let out = null;
  for (const unit of Object.keys(BAR_START)){
    const g = [];
    for (const p of pts){   // pts od najstarszego
      const t = dayNum(BAR_START[unit](new Date(p.x))), l = g[g.length - 1];
      if (l && l.t === t){ l.y += p.y; l.count++; delete l.sub; } else g.push({t, x:p.x, y:p.y, sub:p.sub, count:1});
    }
    // szerokość tak, żeby dwa najbliższe słupki dzieliła przerwa BAR_GAP: odstęp środków = k × (iw − szerokość)
    let w = BAR_MAX;
    if (g.length > 1){
      const k = Math.min(...g.slice(1).map((q, i) => q.t - g[i].t)) / (g[g.length - 1].t - g[0].t);
      w = Math.min(BAR_MAX, (k * iw - BAR_GAP) / (1 + k));
    }
    out = {unit, pts:g, bw:Math.max(1, w)};
    if (w >= BAR_MIN) break;
  }
  return out;
}
function drawCharts(){ $$('[data-chart]').forEach(h => { const s = CHARTS.get(h.dataset.chart); if (s) drawChart(h, s); }); drawExChart(); }
function drawChart(host, spec){
  if (spec.type === 'wt') return drawWt(host, spec);
  const W = Math.max(260, Math.floor(host.clientWidth || 320)), H = spec.h || 196, m = {l:46, r:16, t:22, b:26};
  const iw = W - m.l - m.r, ih = H - m.t - m.b, bar = spec.type === 'bar';
  const G = bar ? barGroups(spec.pts, iw) : null, P = G ? G.pts : spec.pts, n = P.length, ys = P.map(p => p.y), bw = G ? G.bw : 0;
  if (G){
    const h3 = host.previousElementSibling, title = G.unit === 'day' && P.every(p => p.count === 1) ? spec.title : `${spec.base}, suma ${BAR_UNITS[G.unit]}`;
    if (h3){ h3.textContent = title; host.setAttribute('aria-label', title); }
  }
  let lo = spec.type === 'bar' ? 0 : Math.min(...ys), hi = Math.max(...ys);
  if (spec.type !== 'bar'){ const pad = (hi - lo) * 0.2 || Math.max(1, hi * 0.1); lo = Math.max(0, lo - pad); hi += pad; }
  if (hi <= lo) hi = lo + 1;
  const ticks = niceTicks(lo, hi, spec.h ? 3 : 4), y0 = ticks[0], y1 = ticks[ticks.length - 1];
  // D3 (E2-16): oś pozioma według dat, jak na wykresie masy ciała (przerwa w treningach to przerwa na wykresie)
  const T = P.map(p => G ? p.t : Date.parse(p.x) / 864e5), real = T[n - 1] - T[0];
  // punkty linii z niecałej doby nie rozjeżdżają się na całą szerokość: oś obejmuje wtedy dobę, z punktami na środku
  const short = !G && real < 1, span = short ? 1 : real, t0 = short ? T[0] - (1 - real) / 2 : T[0];
  const x0 = m.l + bw / 2, xw = iw - bw;
  const XT = t => span > 0 ? x0 + (t - t0) / span * xw : m.l + iw / 2;
  const X = i => XT(T[i]);
  const Y = v => m.t + ih - (v - y0) / (y1 - y0) * ih;
  let s = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true"><g class="grid">`;
  s += ticks.map(t => `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(t).toFixed(1)}" y2="${Y(t).toFixed(1)}"/>`).join('') + '</g>';
  s += ticks.map(t => `<text x="${m.l - 8}" y="${(Y(t) + 4).toFixed(1)}" text-anchor="end">${fmtTick(t)}</text>`).join('');
  const nl = !short && span >= 1 ? Math.max(2, Math.min(Math.floor(iw / 72), Math.round(span) + 1)) : 1, long = span > 330 || (G && G.unit !== 'day' && G.unit !== 'week');
  const labels = [];
  for (let k = 0; k < nl; k++){
    const t = nl === 1 ? T[0] : t0 + span * k / (nl - 1), d = G ? dayNumDate(Math.round(t)) : new Date(t * 864e5);
    const txt = fmtDate(d, long ? {month:'short', year:'2-digit'} : {day:'numeric', month:'short'});
    if (!labels.some(l => l.txt === txt)) labels.push({txt, x:nl === 1 ? m.l + iw / 2 : XT(t), k});
  }
  s += labels.map(l => `<text x="${(nl === 1 ? l.x : l.k === 0 ? l.x - bw / 2 : l.k === nl - 1 ? l.x + bw / 2 : l.x).toFixed(1)}" y="${H - 6}" text-anchor="${nl === 1 ? 'middle' : l.k === 0 ? 'start' : l.k === nl - 1 ? 'end' : 'middle'}">${l.txt}</text>`).join('');
  s += `<line class="xh" x1="0" x2="0" y1="${m.t}" y2="${m.t + ih}" visibility="hidden"/>`;
  if (spec.type === 'bar'){
    const base = Y(y0);
    P.forEach((p, i) => {
      const x = X(i) - bw / 2, y = Y(p.y), r = Math.min(4, bw / 2, base - y);
      if (base - y < 0.5) return;
      s += `<path fill="var(--accent)" d="M${x.toFixed(1)},${base.toFixed(1)}V${(y + r).toFixed(1)}Q${x.toFixed(1)},${y.toFixed(1)} ${(x + r).toFixed(1)},${y.toFixed(1)}H${(x + bw - r).toFixed(1)}Q${(x + bw).toFixed(1)},${y.toFixed(1)} ${(x + bw).toFixed(1)},${(y + r).toFixed(1)}V${base.toFixed(1)}Z"/>`;
    });
  } else {
    const d = P.map((p, i) => (i ? 'L' : 'M') + X(i).toFixed(1) + ',' + Y(p.y).toFixed(1)).join(''), dense = n > 40;
    s += `<path d="${d}" fill="none" stroke="var(--accent)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>`;
    s += P.map((p, i) => `<circle cx="${X(i).toFixed(1)}" cy="${Y(p.y).toFixed(1)}" r="${dense ? 2 : 4}" fill="var(--accent)" stroke="var(--surface)" stroke-width="${dense ? 0 : 2}"/>`).join('');
  }
  const li = n - 1, ly = Y(P[li].y);
  s += `<text class="end" x="${Math.min(X(li) + bw / 2, W - 2).toFixed(1)}" y="${(ly - 9 < m.t - 6 ? ly + 18 : ly - 9).toFixed(1)}" text-anchor="end">${fmtTick(P[li].y)}</text>`;
  s += `<circle class="hl" r="6" fill="none" stroke="var(--ink)" stroke-width="2" visibility="hidden"/></svg><div class="ctip" hidden></div>`;
  host.innerHTML = s;
  const tip = $('.ctip', host), xh = $('.xh', host), hl = $('.hl', host);
  const show = e => {
    const r = host.getBoundingClientRect(); const px = e.clientX - r.left;
    let i = 0, best = Infinity; for (let k = 0; k < n; k++){ const dd = Math.abs(X(k) - px); if (dd < best){ best = dd; i = k; } }
    const p = P[i], x = X(i), y = Y(p.y);
    xh.setAttribute('x1', x); xh.setAttribute('x2', x); xh.setAttribute('visibility', 'visible');
    if (spec.type !== 'bar'){ hl.setAttribute('cx', x); hl.setAttribute('cy', y); hl.setAttribute('visibility', 'visible'); }
    tip.hidden = false; tip.innerHTML = `<b>${fmtN(p.y)} ${esc(spec.unit)}</b>${p.sub ? ' ' + esc(p.sub) : ''}<br>${G && G.unit !== 'day' ? esc(barLabel(G.unit, p.t)) : fmtDate(p.x, {weekday:'short', day:'numeric', month:'short'})}${p.count > 1 ? ` · ${p.count} ${pl(p.count, 'trening', 'treningi', 'treningów')}` : ''}`;
    tip.style.left = Math.min(Math.max(x, 70), W - 70) + 'px'; tip.style.top = Math.max(y, 40) + 'px';
  };
  const hide = () => { tip.hidden = true; xh.setAttribute('visibility', 'hidden'); hl.setAttribute('visibility', 'hidden'); };
  host.onpointermove = show; host.onpointerdown = show; host.onpointerleave = hide;
}
/* ---------- masa ciała (dane w dokumencie diety: DIET.wt) ---------- */
const WT_RANGES = [['30', '30 dni', 30], ['90', '90 dni', 90], ['all', 'Wszystko', 0]];
const wtDays = () => Object.keys(DIET.wt).sort();
const dietReady = () => !fireOn() || dietLoaded;   // jak dietCanEdit, ale bez komunikatu (do wyglądu przycisków)
const WT_TREND_MIN = 3;   // tyle pomiarów w każdym z dwóch porównywanych tygodni potrzeba do trendu (E4-11)
// pomiary z 7 dni kończących się na day (tylko dni z pomiarem)
const wt7 = day => [0, 1, 2, 3, 4, 5, 6].map(i => DIET.wt[shiftKey(day, -i)]).filter(v => v != null);
function wtAvg7(day){ const L = wt7(day); return L.length ? L.reduce((a, v) => a + v, 0) / L.length : null; }
// ilu pomiarów brakuje do trendu: [w 7 dniach kończących się na day, w 7 dniach przed nimi]
const wtMissing = day => [day, shiftKey(day, -7)].map(d => Math.max(0, WT_TREND_MIN - wt7(d).length));
function wtTrend(day){ return wtMissing(day).some(Boolean) ? null : wtAvg7(day) - wtAvg7(shiftKey(day, -7)); }
// „brakuje 2 pomiarów z ostatnich 7 dni i 1 z poprzednich 7 dni”; names = nazwy obu okresów
function wtMissTxt(day, names = ['ostatnich 7 dni', 'poprzednich 7 dni']){
  return 'brakuje ' + wtMissing(day).map((n, i) => [n, names[i]]).filter(x => x[0]).map(([n, kiedy], i) => `${n}${i ? '' : n === 1 ? ' pomiaru' : ' pomiarów'} z ${kiedy}`).join(' i ');
}
const fmtKg = v => (v < 0 ? '−' : '') + Math.abs(v).toLocaleString('pl-PL', {minimumFractionDigits:1, maximumFractionDigits:1});
function wtCard(){
  const days = wtDays(), ok = dietReady();
  const add = `<button class="btn sm primary" data-act="wtAdd" ${ok ? '' : 'disabled'}>${svg('plus','i s')}Waga</button>`;
  let h = `<section class="chart-card wt-card"><div class="wt-h"><h3>Masa ciała</h3>${add}</div>`;
  if (!days.length) return h + `<p class="note" style="margin:0 0 4px">Waż się rano, po toalecie – średnia z tygodnia pokaże trend.</p></section>`;
  const today = dietToday(), last = days[days.length - 1], avg = wtAvg7(today), tr = wtTrend(today);
  const tile = (l, v) => `<div class="tile"><div class="l">${l}</div><div class="v">${v}</div></div>`;
  h += `<div class="tiles">${tile('Ostatni · ' + esc(fmtDate(keyToDate(last))), fmtKg(DIET.wt[last]) + ' <small>kg</small>')}${tile('Średnia 7 dni', avg != null ? fmtKg(avg) + ' <small>kg</small>' : '–')}</div>`;
  h += `<p class="small wt-tr">${tr != null ? `Trend: <b>${tr > 0 ? '+' : ''}${fmtKg(Math.round(tr * 10) / 10)} kg/tydz.</b> <span class="muted">(średnia 7 dni dziś i tydzień temu)</span>` : `<span class="muted">Trend pokażę od ${WT_TREND_MIN} pomiarów w każdym z dwóch tygodni – ${wtMissTxt(today)}.</span>`}</p>`;
  const rg = WT_RANGES.find(r => r[0] === ui.wtRange) || WT_RANGES[0];
  const from = rg[2] ? shiftKey(today, -(rg[2] - 1)) : days[0], inR = days.filter(k => k >= from);
  h += `<div class="prog-rg"><div class="seg" role="group" aria-label="Okres wykresu masy ciała">${WT_RANGES.map(r => `<button data-act="wtRange" data-v="${r[0]}" aria-pressed="${r === rg}">${r[1]}</button>`).join('')}</div></div>`;
  if (inR.length){
    const id = 'c' + (++chartSeq);
    CHARTS.set(id, {type:'wt', unit:'kg', from, to:rg[2] ? today : days[days.length - 1], pts:inR.map(k => ({x:k, y:DIET.wt[k], a:wtAvg7(k)}))});
    h += `<div class="chart" data-chart="${id}" role="img" aria-label="Wykres masy ciała"></div>`;
  } else h += `<p class="note">W tym okresie nie ma pomiarów. Wybierz dłuższy okres.</p>`;
  h += `<div class="wt-f"><button class="btn sm" data-act="wtList">Pomiary · ${days.length}</button><span class="small muted">kropki – pomiary, linia – średnia 7 dni</span></div></section>`;
  return h;
}
// wykres masy: oś X według dat (dni bez pomiaru zostają przerwą), kropki = pomiary, linia = średnia 7-dniowa
function drawWt(host, spec){
  const W = Math.max(260, Math.floor(host.clientWidth || 320)), H = 196, m = {l:46, r:16, t:22, b:26};
  const iw = W - m.l - m.r, ih = H - m.t - m.b, P = spec.pts, n = P.length;
  const t0 = keyToDate(spec.from).getTime(), t1 = keyToDate(spec.to).getTime(), span = t1 - t0;
  const X = k => span > 0 ? m.l + (keyToDate(k).getTime() - t0) / span * iw : m.l + iw / 2;
  const ys = P.flatMap(p => [p.y, p.a]).filter(v => v != null);
  let lo = Math.min(...ys), hi = Math.max(...ys); const pad = Math.max(0.5, (hi - lo) * 0.2); lo -= pad; hi += pad;
  const ticks = niceTicks(lo, hi, 4), y0 = ticks[0], y1 = ticks[ticks.length - 1];
  const Y = v => m.t + ih - (v - y0) / (y1 - y0) * ih;
  let s = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true"><g class="grid">`;
  s += ticks.map(t => `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(t).toFixed(1)}" y2="${Y(t).toFixed(1)}"/>`).join('') + '</g>';
  s += ticks.map(t => `<text x="${m.l - 8}" y="${(Y(t) + 4).toFixed(1)}" text-anchor="end">${fmtTick(t)}</text>`).join('');
  const nl = span > 0 ? Math.max(2, Math.min(Math.floor(iw / 72), Math.round(span / 864e5) + 1)) : 1, lab = [];
  for (let k = 0; k < nl; k++) lab.push(nl === 1 ? spec.from : shiftKey(spec.from, Math.round(k * span / 864e5 / (nl - 1))));
  s += [...new Set(lab)].map((k, i, a) => `<text x="${X(k).toFixed(1)}" y="${H - 6}" text-anchor="${a.length === 1 ? 'middle' : i === 0 ? 'start' : i === a.length - 1 ? 'end' : 'middle'}">${fmtDate(keyToDate(k))}</text>`).join('');
  s += `<line class="xh" x1="0" x2="0" y1="${m.t}" y2="${m.t + ih}" visibility="hidden"/>`;
  s += P.map(p => `<circle cx="${X(p.x).toFixed(1)}" cy="${Y(p.y).toFixed(1)}" r="3.5" fill="var(--accent)" fill-opacity=".3" stroke="var(--accent)" stroke-opacity=".6" stroke-width="1.2"/>`).join('');
  const A = P.filter(p => p.a != null);
  if (A.length > 1) s += `<path d="${A.map((p, i) => (i ? 'L' : 'M') + X(p.x).toFixed(1) + ',' + Y(p.a).toFixed(1)).join('')}" fill="none" stroke="var(--accent)" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>`;
  const lp = A[A.length - 1];
  if (lp){ const lx = X(lp.x), ly = Y(lp.a); s += `<text class="end" x="${Math.min(lx, W - 2).toFixed(1)}" y="${(ly - 9 < m.t - 6 ? ly + 18 : ly - 9).toFixed(1)}" text-anchor="end">${fmtKg(lp.a)}</text>`; }
  s += `<circle class="hl" r="6" fill="none" stroke="var(--ink)" stroke-width="2" visibility="hidden"/></svg><div class="ctip" hidden></div>`;
  host.innerHTML = s;
  const tip = $('.ctip', host), xh = $('.xh', host), hl = $('.hl', host);
  host.onpointermove = host.onpointerdown = e => {
    const px = e.clientX - host.getBoundingClientRect().left;
    let i = 0, best = Infinity; for (let k = 0; k < n; k++){ const d = Math.abs(X(P[k].x) - px); if (d < best){ best = d; i = k; } }
    const p = P[i], x = X(p.x), y = Y(p.y);
    xh.setAttribute('x1', x); xh.setAttribute('x2', x); xh.setAttribute('visibility', 'visible');
    hl.setAttribute('cx', x); hl.setAttribute('cy', y); hl.setAttribute('visibility', 'visible');
    tip.hidden = false; tip.innerHTML = `<b>${fmtKg(p.y)} kg</b>${p.a != null ? ` · średnia ${fmtKg(p.a)}` : ''}<br>${fmtDate(keyToDate(p.x), {weekday:'short', day:'numeric', month:'short'})}`;
    tip.style.left = Math.min(Math.max(x, 70), W - 70) + 'px'; tip.style.top = Math.max(y, 40) + 'px';
  };
  host.onpointerleave = () => { tip.hidden = true; xh.setAttribute('visibility', 'hidden'); hl.setAttribute('visibility', 'hidden'); };
}
let rzT; addEventListener('resize', () => { clearTimeout(rzT); rzT = setTimeout(drawCharts, 150); });

