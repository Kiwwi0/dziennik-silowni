/* ====================== arkusze ====================== */
// D8 (E6-09c): arkusze zamyka się tylko tymi funkcjami (nie przez `sheets.length = 0` ani `sheets.pop()`) – tylko one zapisują profil kalkulatora
// diety i dbają o wpisy historii przeglądarki („wstecz”, E5-04). Żadna z nich nie rysuje; renderSheet() woła się osobno, jak dotąd.
function openSheet(s){ sheets.push(s); renderSheet(); }
function popSheet(){ const t = topSheet(); if (t && t.type === 'dietCalc') calcSaveProf(); sheets.pop(); histSync(); return t; }
function clearSheets(){ while (sheets.length) popSheet(); histSync(); }
function dropSheet(s){ const i = sheets.indexOf(s); if (i < 0) return; if (i === sheets.length - 1) popSheet(); else { sheets.splice(i, 1); histSync(); } }
function closeSheet(){
  const t = topSheet();
  if (sedDirty(t)) return sedAsk(() => popSheet());   // D3 (E2-14): tło, „X” i Esc nie kasują wpisanych poprawek bez pytania
  popSheet(); renderSheet();
  if (t && t.y != null) $('#sheet').scrollTop = t.y;   // powrót do arkusza pod spodem w to samo miejsce
}
const topSheet = () => sheets[sheets.length - 1];
function sheetHead(title){ return `<div class="sheet-h"><h2>${esc(title)}</h2><button class="iconbtn" data-act="closeSheet" aria-label="Zamknij">${svg('x')}</button></div>`; }
function renderSheet(){
  shareStashSync();
  const w = $('#sheet-wrap'), el = $('#sheet'), s = topSheet();
  scanStop();   // aparat działa tylko w arkuszu skanera
  if (!s){ w.hidden = true; el.innerHTML = ''; fitSheet(); lockBody(); animStop(); ytStop(); bm3dStop(); bm3dMount(); return; }
  w.hidden = false; el.classList.remove('dt-typing'); el.innerHTML = SHEETS[s.type](s); if (!el.querySelector('.sheet-f')) el.insertAdjacentHTML('beforeend', '<div class="sheet-end"></div>'); el.scrollTop = 0; lockBody();
  if (s.type === 'pick') fillPickList();
  if (s.type === 'dietAdd') fillDietList(); else if (s.type === 'dietQty') qtyOut(s); else if (s.type === 'dietProd') prodWarn(); else if (s.type === 'dietGoals') goalsHint(); else if (s.type === 'dietCalc') calcOut(); else if (s.type === 'dietTpl') tplOut(s); else if (s.type === 'dietScan') scanStart();
  animMount(); ytMount(); bm3dMount(); drawExChart();
  const f = $('[autofocus]', el); if (f && matchMedia('(pointer:fine)').matches) f.focus();
  fitSheet();
}
// Klawiatura na iPhonie nie zmniejsza okna strony, tylko zasłania jej dół. Arkusze diety dopasowujemy wtedy do widocznej
// części ekranu (visualViewport), żeby przyklejony pasek z przyciskiem był nad klawiaturą (E5-06, E5-08).
function fitSheet(e){
  const w = $('#sheet-wrap'), v = window.visualViewport; if (!w || !v) return;
  const s = topSheet(), full = Math.max(window.innerHeight, document.documentElement.clientHeight);
  const kb = !!s && /^diet/.test(s.type) && v.scale < 1.05 && full - v.height > 120, was = w.classList.contains('kb');
  if (!kb && !was) return;
  w.classList.toggle('kb', kb);
  w.style.top = kb ? v.offsetTop + 'px' : ''; w.style.height = kb ? v.height + 'px' : ''; w.style.bottom = kb ? 'auto' : '';
  const a = document.activeElement;
  if (kb && (!e || e.type !== 'scroll') && a && w.contains(a) && /^(INPUT|TEXTAREA)$/.test(a.tagName)) a.scrollIntoView({block:'nearest'});   // przy samym przesuwaniu widoku nie cofamy przewinięcia
}
if (window.visualViewport){ visualViewport.addEventListener('resize', fitSheet); visualViewport.addEventListener('scroll', fitSheet); }
function lockBody(){ document.body.classList.toggle('lock', !!topSheet() || (!!ACTIVE && ui.showWorkout)); histSync(); }

/* ---------- „wstecz” (D8, E5-04) ----------
   Zakładki zapisują się w historii przeglądarki (hash), a otwarty arkusz i trening dokładają po jednym wpisie (HD = ile ich jest), więc gest „wstecz”
   zamyka najwyższy arkusz albo zwija trening (nigdy go nie odrzuca) i nie wychodzi ze strony. Liczba wpisów zawsze goni stan (wantDepth):
   histSync() woła się z lockBody() i z funkcji zamykających arkusze, a robota idzie jedną kolejką (hQ), bo history.go() działa z opóźnieniem –
   zmiana zakładki (setHash) musi poczekać, aż wpisy nakładek znikną, inaczej cofnęłaby nas do zamkniętego okna. */
const wantDepth = () => sheets.length + (ACTIVE && ui.showWorkout ? 1 : 0);
const HTOKEN = Math.random().toString(36).slice(2);   // wpisy z poprzedniego załadowania strony (po odświeżeniu) nie są naszymi nakładkami
function hPump(){ while (!hPend && hQ.length) hQ.shift()(); }
function hPush(fn){ hQ.push(fn); if (hQd) return; hQd = true; queueMicrotask(() => { hQd = false; hPump(); }); }
function hGo(n){ hPend++; clearTimeout(hWatch); hWatch = setTimeout(() => { hPend = 0; hPump(); }, 700); history.go(n); }
function histSync(){ if (hDoQ) return; hDoQ = true; hPush(() => { hDoQ = false; histDo(); }); }
function histDo(){
  const w = wantDepth();
  if (w > HD){ if (!HD) HBASE = location.hash; while (HD < w) history.pushState({dz:HTOKEN, n:++HD}, '', location.href); }
  else if (w < HD){ const n = HD - w; HD = w; if (location.hash === HBASE) hGo(-n); }   // hash zmieniony poza setHash: wpisy zostają, ale nic się nie rozjeżdża
}
function setHash(h){ hPush(() => { if (location.hash !== '#' + h) location.hash = h; }); }
function closeTop(){ if (topSheet()) closeSheet(); else if (ACTIVE && ui.showWorkout) ACT.minWorkout(); }
addEventListener('popstate', e => {
  if (hPend){ if (!--hPend){ clearTimeout(hWatch); hPump(); } return; }   // to nasze history.go()
  const st = e.state, d = st && st.dz === HTOKEN ? st.n : 0;
  if (d > HD){ hGo(-(d - HD)); return; }   // „Naprzód” na wpis po już zamkniętej nakładce
  if (d < HD){   // gest „wstecz”: zamykamy tyle nakładek, ile wpisów ubyło
    HD = d;
    for (let w = wantDepth(); w > d; ){ closeTop(); const w2 = wantDepth(); if (w2 >= w) break; w = w2; }   // pytanie „Odrzucić zmiany?” też jest nakładką – wtedy stajemy
    histSync();
  }
});
const SHEETS = {
  ex(s){
    const e = getEx(s.id);
    let h = sheetHead(e.group || 'Ćwiczenie') + mediaHTML(e.id) + `<h2 class="ex-title">${esc(e.name)}</h2>
      <div class="tags">${[e.equipment, e.level, e.mode === 'time' ? 'na czas' : null, e.custom ? 'własne' : null].filter(Boolean).map(t => `<span class="tag">${esc(t)}</span>`).join('')}</div>`;
    h += bodyMap(e);
    if ((e.primary || []).length || (e.secondary || []).length)
      { const m = typeof BODYMAP !== 'undefined' ? exMuscles(e) : null, P = m ? m.p.map(muscleName) : (e.primary || []), Q = m ? m.s.map(muscleName) : (e.secondary || []), R = m && m.st ? m.st.map(muscleName) : [];
        h += `<dl class="muscles" style="margin:0"><dt>Główne mięśnie</dt><dd>${esc(P.join(', ') || '–')}</dd>${Q.length ? `<dt>Pomocnicze</dt><dd>${esc(Q.join(', '))}</dd>` : ''}${R.length ? `<dt>Stabilizujące</dt><dd>${esc(R.join(', '))}</dd>` : ''}</dl>`;
        if (e.group === 'Cardio') h += `<p class="note" style="margin:0">Ćwiczenia cardio nie liczą się do serii na partie.</p>`;
        else if (R.length) h += `<p class="note" style="margin:0">Mięśnie stabilizujące usztywniają ciało albo trzymają ciężar – nie liczą się do serii.</p>`; }
    h += exHistCard(e.id);
    if ((e.steps || []).length) h += `<h3 class="h3">Technika</h3><ol class="steps">${e.steps.map(x => `<li><span>${esc(x)}</span></li>`).join('')}</ol>`;
    if ((e.tips || []).length) h += `<h3 class="h3">Na co uważać</h3><ul class="tips">${e.tips.map(x => `<li>${esc(x)}</li>`).join('')}</ul>`;
    if (e.custom) h += `<div class="row"><button class="btn sm" data-act="customEdit" data-id="${esc(e.id)}">Edytuj ćwiczenie</button><button class="btn sm danger" data-act="customDel" data-id="${esc(e.id)}">${svg('trash','i s')}Usuń</button></div>`;
    if (!s.noAdd) h += `<div class="sheet-f"><button class="btn primary" data-act="exAddToPlan" data-id="${esc(e.id)}">${svg('plus','i s')}Dodaj do planu</button></div>`;
    return h;
  },
  share(s){
    const p = planById(s.plan);
    if (!p || !p.share) return sheetHead('Udostępnij plan') + `<p class="muted" style="margin:0">Ten plan nie jest już udostępniany.</p>`;
    return sheetHead('Udostępnij plan') + `<p class="muted" style="margin:0">Podaj ten kod osobie, która ma dostać plan „${esc(p.name || 'bez nazwy')}”. Wpisze go w zakładce Plany → „Plan z kodu” albo otworzy wysłany link.</p>
      <div class="share-code" aria-label="Kod planu">${shareFmt(p.share)}</div>
      <div class="row"><button class="btn primary" data-act="shareSend" data-plan="${esc(p.id)}">${svg('share','i s')}Wyślij</button><button class="btn" data-act="shareCopy" data-plan="${esc(p.id)}">Kopiuj kod</button></div>
      <p class="note">Druga osoba dostaje kopię: ćwiczenia, serie, ciężary, przerwy i notatki z planu. Twoja historia treningów zostaje u Ciebie. Gdy zmienisz plan, kod będzie dawał nową wersję, a kto dodał plan wcześniej, ma swoją kopię.</p>
      <div class="row"><button class="btn danger sm" data-act="shareStop" data-plan="${esc(p.id)}">Przestań udostępniać</button></div>`;
  },
  shareImp(s){
    let h = sheetHead('Plan z kodu') + `<div class="field"><label class="lbl" for="shcode">Kod planu od innej osoby</label><div class="row" style="flex-wrap:nowrap"><input class="input" id="shcode" maxlength="9" placeholder="np. K7P-2QX" value="${esc(s.code ? shareFmt(s.code) : '')}" autocomplete="off" autocapitalize="characters" spellcheck="false"><button class="btn primary" data-act="shareFind" ${s.busy ? 'disabled' : ''}>Szukaj</button></div></div>`;
    if (s.busy) return h + `<p class="muted" style="margin:0">Szukam planu…</p>`;
    if (s.err) return h + `<p role="alert" style="margin:0;color:var(--bad);font-weight:600">${esc(s.err)}</p>`;
    const d = s.d; if (!d) return h;
    const nSets = d.items.reduce((a, it) => a + workCount(it.sets), 0), nNew = shareCustomPlan(d).add.length;
    const setTxt = it => { const w = workSets(it.sets), t = (w.length ? w : it.sets)[0]; if (!t) return ''; return `${w.length || it.sets.length} × ${it.mode === 'time' ? t.sec + ' s' : t.reps}`; };
    h += `<div class="tpl"><div class="tpl-h"><b>${esc(d.name || 'Plan bez nazwy')}</b></div>
      <p class="muted small" style="margin:0">${d.from ? 'Od: ' + esc(d.from) + ' · ' : ''}${d.items.length} ${pl(d.items.length, 'ćwiczenie', 'ćwiczenia', 'ćwiczeń')} · ${nSets} ${pl(nSets, 'seria', 'serie', 'serii')}</p>
      <ol class="share-list">${d.items.map(it => `<li>${esc(shareExName(d, it.exId))} <span>${setTxt(it)}</span></li>`).join('')}</ol></div>
      ${d.skipped ? `<p class="note" role="status">Pominąłem ${d.skipped} ${pl(d.skipped, 'pozycję', 'pozycje', 'pozycji')} bez serii albo z nieznanym ćwiczeniem.</p>` : ''}
      <p class="note">Plan dodam jako nowy – Twoje obecne plany się nie zmienią.${nNew ? ` Dodam też własne ćwiczenia tej osoby użyte w planie (${nNew}).` : ''}</p>
      <div class="sheet-f"><button class="btn primary" data-act="shareAdd" ${store.ready ? '' : 'disabled'}>${store.ready ? 'Dodaj do moich planów' : 'Wczytuję Twoje plany…'}</button></div>`;
    return h;
  },
  newPlan(){
    const opt = (act, icon, title, sub) => `<button class="dayrow plan-link" data-act="${act}"><div><div class="dn">${svg(icon,'i s')} ${title}</div><div class="dm">${sub}</div></div>${svg('chev','i s chev')}</button>`;
    return sheetHead('Nowy plan') + `<section class="plan">
      ${opt('newPlan', 'plus', 'Pusty plan', 'Ułożysz go sam z ćwiczeń z biblioteki.')}
      ${opt('npTemplates', 'check', 'Gotowy plan', 'FBW albo plan na partie, potem dopasujesz go do siebie.')}
      ${FIRE ? opt('npCode', 'share', 'Plan z kodu', 'Wpisz kod planu, który ktoś Ci udostępnił.') : ''}
    </section>`;
  },
  templates(){
    let h = sheetHead('Gotowe plany') + `<p class="muted" style="margin:0">Wybierz zestaw. Dodam go do Twoich planów, a ciężary i ćwiczenia zmienisz potem w edycji planu.</p>`;
    let g = '';
    for (const t of TEMPLATES){
      if (t.g !== g){ g = t.g; h += `<h3 class="h3">${esc(g)}</h3>`; }
      h += `<div class="tpl"><div class="tpl-h"><b>${esc(t.name)}</b><button class="btn sm primary" data-act="tplAdd" data-id="${t.id}">${svg('plus','i s')}Dodaj</button></div><p class="muted small" style="margin:0">${esc(t.desc)}</p>
        <div class="tpl-days">${t.days.map(([d, items]) => `<div><b>${esc(d)}</b><span>${items.filter(([id]) => EXMAP.has(id)).map(([id]) => esc(getEx(id).name)).join(' · ')}</span></div>`).join('')}</div></div>`;
    }
    return h;
  },
  swap(s){
    const cur = getEx(s.exId), list = swapCandidates(s.exId), seen = new Set([s.exId, ...list.map(e => e.id)]);
    // najpierw podobne (te same mięśnie), potem wszystkie pozostałe z tej samej partii, alfabetycznie
    const rest = allEx().filter(e => e.group === cur.group && !seen.has(e.id)).sort((a, b) => a.name.localeCompare(b.name, 'pl'));
    const row = e => `<button class="exrow" data-act="swapDo" data-id="${esc(e.id)}">${thumb(e.id)}<span><span class="nm">${esc(e.name)}</span><span class="meta" style="display:block">${e.custom ? 'własne · ' : ''}${esc(e.equipment || '')}${exMuscles(e).p.length ? ' · ' + esc(exMuscles(e).p.map(muscleName).join(', ')) : ''}</span></span>${svg('chev','i s chev')}</button>`;
    let h = sheetHead('Zamiennik') + `<p class="muted" style="margin:0">Zamiast <b>${esc(cur.name)}</b>:</p>`;
    h += `<h3 class="h3">Podobne ćwiczenia</h3><div class="exlist">` + (list.map(row).join('') || '<p class="muted">Brak podobnych ćwiczeń w bazie.</p>') + `</div>`;
    if (rest.length) h += `<h3 class="h3">Wszystkie: ${esc(cur.group)}</h3><div class="exlist">` + rest.map(row).join('') + `</div>`;
    return h + `<p class="note" style="margin:0">${s.ctx === 'w' ? 'Zamiana dotyczy tylko dzisiejszego treningu. Plan się nie zmieni.' : 'Ćwiczenie zostanie zamienione w planie, serie i przerwy zostają.'}</p>`;
  },
  addToPlan(s){
    const e = getEx(s.id);
    let h = sheetHead('Dodaj do planu') + `<p class="muted" style="margin:0">${esc(e.name)} trafi na koniec wybranego planu z 3 seriami. Szczegóły zmienisz w edycji planu.</p>`;
    if (!S.plans.length) return h + `<button class="btn primary" data-act="newPlanWith" data-id="${esc(e.id)}">${svg('plus','i s')}Utwórz plan z tym ćwiczeniem</button>`;
    h += `<section class="plan">`;
    for (const p of S.plans) h += `<div class="dayrow"><div class="dn">${esc(p.name || 'Plan bez nazwy')}</div><button class="btn sm" data-act="addToPlanGo" data-plan="${esc(p.id)}" data-id="${esc(e.id)}">Dodaj</button></div>`;
    return h + `</section><button class="btn" data-act="newPlanWith" data-id="${esc(e.id)}">${svg('plus','i s')}Nowy plan z tym ćwiczeniem</button>`;
  },
  pick(s){
    return sheetHead(s.target.kind === 'workout' ? 'Dodaj do treningu' : 'Dodaj ćwiczenia') +
      `<div class="search">${svg('search','i s')}<input class="input" id="pickq" type="search" placeholder="Szukaj ćwiczenia" data-bind="pickq" value="${esc(s.q)}" aria-label="Szukaj ćwiczenia" autofocus></div>
      <div class="chips" role="group" aria-label="Partia mięśniowa">${['', ...GROUPS].map(g => `<button class="chip" data-act="pickGroup" data-g="${esc(g)}" aria-pressed="${s.group === g}">${g || 'Wszystkie'}</button>`).join('')}</div>
      <div id="picklist"></div>
      <div class="sheet-f"><button class="btn primary" data-act="pickAdd" id="pickAddBtn" ${s.sel.length ? '' : 'disabled'}>Dodaj${s.sel.length ? ' (' + s.sel.length + ')' : ''}</button></div>`;
  },
  custom(s){
    const f = s.f;
    return sheetHead(s.editId ? 'Edytuj ćwiczenie' : 'Własne ćwiczenie') + `
      <div class="field"><label class="lbl" for="cf-name">Nazwa</label><input class="input" id="cf-name" maxlength="80" data-bind="cf" data-f="name" value="${esc(f.name)}" placeholder="np. Wyciskanie na maszynie Hammer" autofocus></div>
      <div class="row" style="align-items:flex-start"><div class="field" style="flex:1;min-width:140px"><label class="lbl" for="cf-group">Partia mięśniowa</label><select class="input" id="cf-group" data-bind="cf" data-f="group">${GROUPS.map(g => `<option ${f.group === g ? 'selected' : ''}>${g}</option>`).join('')}</select></div>
      <div class="field" style="flex:1;min-width:140px"><label class="lbl" for="cf-eq">Sprzęt</label><select class="input" id="cf-eq" data-bind="cf" data-f="equipment">${EQUIPS.map(g => `<option ${f.equipment === g ? 'selected' : ''}>${g}</option>`).join('')}</select></div></div>
      <div class="field"><span class="lbl">Rodzaj serii</span><div class="seg" role="group"><button data-act="cfMode" data-mode="reps" aria-pressed="${f.mode !== 'time'}">Powtórzenia</button><button data-act="cfMode" data-mode="time" aria-pressed="${f.mode === 'time'}">Czas</button></div></div>
      ${cfMuscles(f)}
      <div class="field"><label class="lbl" for="cf-steps">Technika (każdy krok w nowej linii)</label><textarea class="input" id="cf-steps" maxlength="3000" data-bind="cf" data-f="steps">${esc(f.steps)}</textarea></div>
      <div class="field"><label class="lbl" for="cf-tips">Na co uważać (opcjonalnie)</label><textarea class="input" id="cf-tips" maxlength="3000" data-bind="cf" data-f="tips">${esc(f.tips)}</textarea></div>
      <div class="sheet-f"><button class="btn primary" data-act="customSave">Zapisz ćwiczenie</button></div>`;
  },
  day(s){
    const list = SESS.filter(x => dayKey(new Date(x.date)) === s.key).sort((a, b) => new Date(a.date) - new Date(b.date));
    if (!list.length) return sheetHead('Treningi') + '<p class="muted">Tego dnia nie ma już zapisanych treningów.</p>';
    return sheetHead(fmtDate(list[0].date, {weekday:'long', day:'numeric', month:'long'})) + `<p class="muted" style="margin:0">${list.length} ${pl(list.length, 'trening', 'treningi', 'treningów')} tego dnia. Wybierz, który otworzyć.</p>
      <div class="exlist">${list.map(x => sessRow(x).replace('<span class="m">', `<span class="m">${new Date(x.date).toLocaleTimeString('pl-PL', {hour:'2-digit', minute:'2-digit'})} · `)).join('')}</div>`;
  },
  session(s){
    if (s.edit && s.isNew) return sessEditHTML(s);
    const x = SESS.find(q => q.id === s.id); if (!x){ s.edit = null; return sheetHead('Trening') + '<p class="muted">Ten trening został usunięty.</p>'; }
    if (s.edit) return sessEditHTML(s);
    let h = sheetHead(x.dayName || 'Trening') + `<p class="muted" style="margin:0">${fmtDate(x.date, {weekday:'long', day:'numeric', month:'long', year:'numeric'})}${x.planName && x.planName !== x.dayName ? ' · ' + esc(x.planName) : ''}</p>
      <div class="tiles"><div class="tile"><div class="l">Czas</div><div class="v">${x.dur ? fmtDur(x.dur) : '–'}</div></div><div class="tile"><div class="l">Serie</div><div class="v">${sessSets(x)}</div></div>
      <div class="tile"><div class="l">Objętość</div><div class="v">${fmtN(Math.round(sessVol(x)))} <small>kg</small></div></div><div class="tile"><div class="l">Ćwiczenia</div><div class="v">${(x.ex || []).length}</div></div></div>`;
    for (const e of x.ex || []){
      h += `<div class="stack" style="gap:6px"><div class="row" style="flex-wrap:nowrap">${thumb(e.exId)}<b style="flex:1;min-width:0">${esc(getEx(e.exId).missing ? e.name : getEx(e.exId).name)}</b></div>
        <div class="set-list">${(e.sets || []).map(t => `<span${isWarm(t) ? ' class="wu"' : ''}>${isWarm(t) ? '<b>R</b> ' : ''}${esc(e.mode === 'time' ? fmtN(t.sec) + ' s' + (t.kg ? ' · ' + fmtN(t.kg) + ' kg' : '') : (t.kg ? fmtN(t.kg) + ' kg × ' : '') + (t.reps ?? 0))}</span>`).join('')}</div>${e.note ? `<p class="note" style="margin:0">„${esc(e.note)}”</p>` : ''}</div>`;
    }
    return h + `<div class="row"><button class="btn sm" data-act="sedOpen">${svg('edit','i s')}Edytuj</button><button class="btn sm danger" data-act="sessDel" data-id="${esc(x.id)}">${svg('trash','i s')}Usuń trening</button></div>`;
  },
  settings(s){
    const st = S.settings;
    const stp = (f, label) => `<div class="rests"><div><span>${label}</span><span class="stepper"><button class="iconbtn sm" data-act="setStep" data-f="${f}" data-d="-15" aria-label="Krócej">−</button><b>${fmtRest(st[f])}</b><button class="iconbtn sm" data-act="setStep" data-f="${f}" data-d="15" aria-label="Dłużej">+</button></span></div></div>`;
    const th = (() => { try { return localStorage.getItem('theme') || 'auto'; } catch (e) { return 'auto'; } })();
    return sheetHead('Ustawienia') + `<h3 class="h3">Wygląd</h3>
      <div class="field"><span class="lbl" id="th-l">Motyw</span><div class="seg th-seg" role="group" aria-labelledby="th-l">${[['auto', 'Jak w telefonie'], ['light', 'Jasny'], ['dark', 'Ciemny']].map(([v, n]) => `<button data-act="setTheme" data-v="${v}" aria-pressed="${th === v}">${n}</button>`).join('')}</div></div>
      <h3 class="h3">Przerwy (dla nowych ćwiczeń)</h3>${stp('restSet', 'Między seriami')}${stp('restEx', 'Po ćwiczeniu')}
      <label class="toggle"><input type="checkbox" id="st-auto" data-bind="setting" data-f="autoRest" ${st.autoRest ? 'checked' : ''}>Uruchamiaj przerwę automatycznie po odhaczeniu serii</label>
      <label class="toggle"><input type="checkbox" id="st-sound" data-bind="setting" data-f="sound" ${st.sound ? 'checked' : ''}>Sygnał dźwiękowy na koniec przerwy</label>
      <p class="note" style="margin:-6px 0 0">Dźwięk nie zadziała, gdy telefon jest wyciszony przełącznikiem z boku albo ekran jest zablokowany, a iPhone nie wibruje ze strony, więc wtedy koniec przerwy pokaże tylko ekran.</p>
      <label class="toggle"><input type="checkbox" id="st-rir" data-bind="setting" data-f="askRir" ${st.askRir !== false ? 'checked' : ''}>Pytaj o zapas powtórzeń</label>
      <div class="field"><label class="lbl" for="st-pw">Treningów w tygodniu (cel serii na mapie mięśni)</label><select class="input" id="st-pw" data-bind="setting" data-f="perWeek">${[1, 2, 3, 4, 5, 6].map(v => `<option value="${v}" ${perWeek() === v ? 'selected' : ''}>${v} · cel ${WK_TARGET[v]} serii na partię</option>`).join('')}</select></div>
      <div class="field"><label class="lbl" for="st-bar">Gryf do kalkulatora talerzy</label><select class="input" id="st-bar" data-bind="setting" data-f="bar">${[20, 15, 10].map(v => `<option value="${v}" ${+st.bar === v ? 'selected' : ''}>${v} kg</option>`).join('')}</select></div>
      <h3 class="h3">Zapis danych</h3>
      <p class="note">${store.mode === 'fire' ? `Plany i historia konta „${esc(FOLDER ? FOLDER.name : '')}” zapisują się w internecie. Otworzysz je na każdym urządzeniu, wybierając to samo konto.` : store.mode === 'cloud' ? 'Plany i historia zapisują się na twoim koncie claude.ai, więc widzisz je na telefonie i na komputerze.' : 'Plany i historia zapisują się tylko w tej przeglądarce. Zrób kopię zapasową poniżej.'}</p>
      ${lastErr ? `<p class="note" role="note">Dla pomocy technicznej – ostatni błąd synchronizacji (${esc(lastErr.where)}, ${esc(new Date(lastErr.at).toLocaleTimeString('pl-PL', {hour:'2-digit', minute:'2-digit'}))}): ${esc(lastErr.code)}.</p>` : ''}
      <h3 class="h3">Źródła danych</h3>
      <p class="note"><span>Model mięśni: BodyParts3D, © The Database Center for Life Science, <a class="src-a" href="https://creativecommons.org/licenses/by-sa/2.1/jp/deed.pl" target="_blank" rel="noopener noreferrer">CC BY-SA 2.1 Japan</a> (<a class="src-a" href="https://lifesciencedb.jp/bp3d/" target="_blank" rel="noopener noreferrer">lifesciencedb.jp/bp3d</a>). Model uproszczony i przerobiony na potrzeby aplikacji; przeróbka podlega tej samej licencji.</span></p>
      <p class="note"><span>Płaski manekin z mięśniami: <a class="src-a" href="https://github.com/HichamELBSI/react-native-body-highlighter" target="_blank" rel="noopener noreferrer">react-native-body-highlighter</a>, © 2022 ELABBASSI Hicham, licencja MIT; podział na części: Dziennik siłowni.</span></p>
      <p class="note">Skaner kodów kreskowych korzysta z bazy Open Food Facts (openfoodfacts.org, licencja ODbL). Zeskanowane produkty trafiają do wspólnej bazy aplikacji, bez informacji, kto je dodał (kody sklepowe, np. towaru na wagę, zostają tylko u ciebie). Twoja poprawka produktu działa od razu u ciebie, a zgłoszona do wspólnej bazy – po sprawdzeniu przez właściciela aplikacji. Wspólna baza produktów łączy dane Open Food Facts z poprawkami użytkowników i jest dostępna na tej samej licencji ODbL.</p>
      ${isOwnerAcc() ? '<h3 class="h3">Zgłoszenia poprawek</h3><p class="note">Poprawki wspólnej bazy zgłoszone przez użytkowników czekają na Twoje sprawdzenie.</p><div class="row"><button class="btn sm" data-act="repOpen">Pokaż zgłoszenia</button></div>' : ''}
      <h3 class="h3">Kopia zapasowa</h3>
      <div id="bk-box" class="stack">${backupBox(s)}</div>
      <div class="field"><label class="lbl" for="imp">Przywróć z kopii (plik albo wklejony tekst)</label><textarea class="input" id="imp" placeholder="Wklej tutaj skopiowane dane"></textarea></div>
      <div class="row"><button class="btn sm" data-act="importAsk">Przywróć dane</button><button class="btn sm" data-act="impPick">Wybierz plik kopii</button><input type="file" id="impfile" accept=".json,application/json,text/plain" hidden></div>`;
  },
  summary(s){
    const x = SESS.find(q => q.id === s.id); if (!x) return sheetHead('Podsumowanie') + '<p class="muted">Brak treningu.</p>';
    let up = 0, rows = '', recs = 0, rm = false;
    const list = sessEx(x);   // E3-24: ćwiczenie wpisane dwa razy to jeden wiersz
    for (const e of list){
      const bw = isBW(e.exId), prev = lastFor(e.exId, x.id, e.mode, x.date), name = getEx(e.exId).missing ? e.name : getEx(e.exId).name;
      const found = newRecords(e, x, bw); recs += found.length;
      const c = prev ? cmpLast(e, prev, bw) : {up:false, html:'<span class="cmp new">pierwszy raz</span>'};
      if (c.up) up++; if (c.unit === 'kg 1RM') rm = true;
      const sets = e.all.map(t => (isWarm(t) ? 'R ' : '') + setShort(t, e.mode, bw)).join(' · ');   // F2: rozgrzewki widać z literą R, ale porównanie i rekordy liczą tylko serie robocze
      rows += `<div class="sum-row"><div><b>${esc(name)}</b><span>${esc(sets)}</span>${found.map(r => `<span class="rec">${esc(r)}</span>`).join('')}</div>${c.html}</div>`;
    }
    const n = list.length;
    return sheetHead('Trening zapisany') + `<p class="sum-lead">${up ? `Lepiej niż ostatnio w ${up} z ${n} ${pl(n, 'ćwiczenia', 'ćwiczeń', 'ćwiczeń')}. Dobra robota!` : 'Trening zapisany. Porównanie z poprzednim razem poniżej.'}${recs ? ` <b class="rec">${recs === 1 ? 'Nowy rekord!' : `Nowe rekordy: ${recs}!`}</b>` : ''}</p>
      <div class="tiles"><div class="tile"><div class="l">Czas</div><div class="v">${fmtDur(x.dur || 0)}</div></div><div class="tile"><div class="l">Serie</div><div class="v">${sessSets(x)}</div></div>
      <div class="tile"><div class="l">Objętość</div><div class="v">${fmtN(Math.round(sessVol(x)))} <small>kg</small></div></div><div class="tile"><div class="l">Ćwiczenia</div><div class="v">${n}</div></div></div>
      <h3 class="h3">W porównaniu z poprzednim razem</h3><div class="sum-list">${rows}</div>${rm ? '<p class="note" style="margin:0">1RM to szacowane maksimum na jedno powtórzenie – ta sama miara co w Postępach.</p>' : ''}
      <div class="sheet-f"><button class="btn primary" data-act="closeSheet">Gotowe</button></div>`;
  },
  finish(s){
    const sess = buildSession(); const linked = ACTIVE.ex.some(x => x.itemId) && planById(ACTIVE.planId);
    const staleTxt = isStale() ? `<p class="note" style="margin:0">Trening „${esc(ACTIVE.dayName)}” z ${esc(fmtDate(new Date(ACTIVE.startedAt).toISOString(), {weekday:'long', day:'numeric', month:'long'}))} nie został zakończony. Zapisz go teraz, żeby nie przepadł. Czas liczę do ostatniej odhaczonej serii.</p>` : '';
    return sheetHead('Zakończ trening') + staleTxt + (s.auto ? `<p class="muted" style="margin:0">Wszystkie serie zrobione. Zapisać trening? Jeśli chcesz jeszcze coś dorobić, zamknij to okno.</p>` : '') + `<div class="tiles"><div class="tile"><div class="l">Czas</div><div class="v">${fmtDur(sess.dur)}</div></div><div class="tile"><div class="l">Serie</div><div class="v">${sessSets(sess)}</div></div>
      <div class="tile"><div class="l">Objętość</div><div class="v">${fmtN(Math.round(sessVol(sess)))} <small>kg</small></div></div><div class="tile"><div class="l">Ćwiczenia</div><div class="v">${sess.ex.length}</div></div></div>
      ${sess.ex.length ? '' : '<p class="note">Nie odhaczyłeś żadnej serii, więc nie ma czego zapisać.</p>'}
      ${linked ? `<label class="toggle"><input type="checkbox" id="fin-upd" ${s.upd ? 'checked' : ''} data-bind="finUpd">Zapisz dzisiejsze ciężary i wyższe powtórzenia w planie</label>` : ''}
      <div class="sheet-f" style="flex-wrap:wrap"><button class="btn primary" data-act="finishSave" ${sess.ex.length ? '' : 'disabled'}>Zapisz trening</button><button class="btn danger" data-act="discardAsk">Odrzuć</button></div>`;
  },
  folders(){
    let h = sheetHead('Kto ćwiczy?') + `<section class="plan">${FOLDERS.map(f => { const cur = FOLDER && f.id === FOLDER.id; return `<button class="dayrow plan-link" data-act="folderOpen" data-id="${esc(f.id)}"><div><div class="dn">${esc(f.name)}</div>${cur ? '<div class="dm">otwarty teraz</div>' : delStuck(f.id) ? '<div class="dm">usuwanie przerwane – stuknij, żeby dokończyć</div>' : ''}</div>${cur ? svg('check','i s') : svg('chev','i s chev')}</button>`; }).join('')}</section>` + newFolderField();
    if (FOLDER) h += `<h3 class="h3">Konto „${esc(FOLDER.name)}”</h3>
      <div class="field"><label class="lbl" for="rnfolder">Zmień nazwę</label><div class="row" style="flex-wrap:nowrap"><input class="input" id="rnfolder" maxlength="40" value="${esc(FOLDER.name)}" autocomplete="off"><button class="btn" data-act="folderRename">Zapisz</button></div></div>
      ${(cf => !cf ? '' : cf.pin
        ? `<div class="row"><button class="btn sm" data-act="pinChange">${svg('edit','i s')}Zmień PIN i wyloguj inne urządzenia</button></div>`
        : `<p class="note" style="margin:0">To konto nie ma PIN-u. Z PIN-em tylko ktoś, kto go zna, otworzy je na nowym telefonie lub w nowej przeglądarce.</p><div class="row"><button class="btn sm" data-act="pinSetOwn">Ustaw PIN</button></div>`)(FOLDERS.find(x => x.id === FOLDER.id))}
      <div class="row"><button class="btn danger sm" data-act="folderDelete">${svg('trash','i s')}Usuń to konto</button></div>`;
    return h;
  },
  pin(s){
    const m = pinMode(s); s.shown = m;
    const inp = (id, lbl) => `<div class="field"><label class="lbl" for="${id}">${lbl}</label><input class="input" id="${id}" type="password" inputmode="numeric" pattern="[0-9]*" maxlength="4" autocomplete="off" style="letter-spacing:.4em;font-size:1.3em;max-width:9em"></div>`;
    const err = s.err ? `<p role="alert" style="margin:0;color:var(--bad);font-weight:600">${esc(s.err)}</p>` : '';
    if (m === 'wait') return sheetHead(s.name) + '<div class="card muted">Sprawdzam konto…</div>';
    if (m === 'nopin') return sheetHead('Konto bez PIN-u') + `<p style="margin:0">Konto „${esc(s.name)}” nie ma jeszcze PIN-u. Ustawić go może urządzenie, na którym to konto jest już otwarte, albo właściciel aplikacji.</p>`
      + `<div class="sheet-f"><button class="btn" data-act="closeSheet">Zamknij</button></div>`;
    if (m === 'gone') return sheetHead(s.name) + '<p style="margin:0">Tego konta już nie ma.</p>'
      + `<div class="sheet-f"><button class="btn" data-act="closeSheet">Zamknij</button></div>`;
    if (m === 'del') return sheetHead('Potwierdź PIN-em') + `<p style="margin:0">Wpisz PIN konta „${esc(s.name)}”, żeby je <b>na zawsze usunąć</b> razem z planami i historią treningów.</p>`
      + inp('pin1', 'PIN') + err
      + `<div class="sheet-f"><button class="btn" data-act="closeSheet">Anuluj</button><button class="btn danger fill" data-act="pinGo" ${s.busy ? 'disabled' : ''}>${s.busy ? 'Sprawdzam…' : 'Usuń konto'}</button></div>`;
    if (m === 'change') return sheetHead('Zmień PIN') + `<p style="margin:0">Podaj obecny PIN i nowy. Pozostałe urządzenia zostaną wylogowane z konta „${esc(s.name)}” i będą musiały podać nowy PIN.</p>`
      + inp('pin0', 'Obecny PIN') + inp('pin1', 'Nowy PIN') + inp('pin2', 'Powtórz nowy PIN') + err
      + (s.wait ? `<p class="note" role="status" style="margin:0">Konto jeszcze nie potwierdziło zmiany (brak połączenia?). PIN nie jest zmieniony, dopóki nie wróci internet – zostaw tę stronę otwartą. Do tego czasu obowiązuje stary PIN.</p>` : '')
      + `<div class="sheet-f"><button class="btn" data-act="closeSheet">Anuluj</button><button class="btn primary" data-act="pinGo" ${s.busy ? 'disabled' : ''}>${s.busy ? (s.wait ? 'Czekam na konto…' : 'Sprawdzam…') : 'Zmień PIN'}</button></div>`;
    const txt = m === 'enter' ? (s.changed ? `PIN do konta „${esc(s.name)}” został zmieniony na innym urządzeniu. Podaj nowy PIN.` : `Podaj 4-cyfrowy PIN do konta „${esc(s.name)}”. Na tym urządzeniu wystarczy zrobić to raz.`)
      : m === 'new' ? `Ustaw 4-cyfrowy PIN do nowego konta „${esc(s.name)}”. Bez niego nikt inny nie zobaczy ani nie usunie planów i treningów.`
      : `Konto „${esc(s.name)}” nie ma PIN-u. Ustaw 4 cyfry – od teraz nowe telefony i przeglądarki otworzą je tylko po podaniu PIN-u.`;
    return sheetHead(m === 'enter' ? 'Podaj PIN' : 'Ustaw PIN') + `<p style="margin:0">${txt}</p>`
      + inp('pin1', m === 'enter' ? 'PIN' : 'Nowy PIN') + (m === 'enter' ? '' : inp('pin2', 'Powtórz PIN')) + err
      + (m === 'enter' ? `<p class="note" style="margin:0">Ze względów bezpieczeństwa możesz spróbować ${GATE_15} razy w ciągu 15 minut i ${GATE_DAY} razy w ciągu doby.</p><p class="note" style="margin:0">Nie pamiętasz PIN-u? Właściciel aplikacji może ustawić nowy – dane zostaną.</p>` : '<p class="note" style="margin:0">Zapamiętaj go – przyda się na każdym nowym telefonie lub przeglądarce.</p>')
      + `<div class="sheet-f"><button class="btn" data-act="closeSheet">Anuluj</button><button class="btn primary" data-act="pinGo" ${s.busy ? 'disabled' : ''}>${s.busy ? 'Sprawdzam…' : m === 'enter' ? 'Otwórz' : 'Ustaw PIN'}</button></div>`;
  },
  manual(s){
    const plans = S.plans.filter(p => p.items.length);
    return sheetHead('Trening ręcznie') + `<p class="muted" style="margin:0">Wpisz zapomniany trening: ustaw, kiedy był, a potem wybierz plan albo pusty trening.</p>
      <label class="field"><span class="lbl">Data i godzina</span><input class="input" type="datetime-local" data-bind="manDate" value="${esc(s.date)}" max="${localDT(new Date().toISOString())}"></label>
      ${plans.length ? `<span class="lbl">Ćwiczenia z planu</span><div class="exlist">${plans.map(p => `<button class="sess" data-act="manGo" data-plan="${esc(p.id)}"><span><span class="d" style="display:block">${esc(p.name || 'Plan bez nazwy')}</span><span class="m">${p.items.length} ${pl(p.items.length, 'ćwiczenie', 'ćwiczenia', 'ćwiczeń')}</span></span></button>`).join('')}</div>` : ''}
      <button class="btn${plans.length ? '' : ' primary'}" data-act="manGo">Pusty trening</button>`;
  },
  confirm(s){
    return sheetHead(s.title) + `<p style="margin:0">${esc(s.text)}</p><div class="sheet-f"${s.ok2 ? ' style="flex-wrap:wrap"' : ''}><button class="btn" data-act="closeSheet">${esc(s.no || 'Anuluj')}</button>${s.ok2 ? `<button class="btn" data-act="confirmOk2">${esc(s.ok2)}</button>` : ''}<button class="btn ${s.danger ? 'danger fill' : 'primary'}" data-act="confirmOk">${esc(s.ok)}</button></div>`;
  },
};
function confirmBox(title, text, ok, run, danger=true){ openSheet({type:'confirm', title, text, ok, run, danger}); }
function fillPickList(){
  const s = topSheet(); const el = $('#picklist'); if (!s || s.type !== 'pick' || !el) return;
  el.innerHTML = groupedRows(filterEx(s.q, s.group, ''), e => {
    const sel = s.sel.includes(e.id);
    return `<div class="pickrow ${sel ? 'sel' : ''}"><button class="exrow" data-act="pickToggle" data-id="${esc(e.id)}" aria-pressed="${sel}">${thumb(e.id)}<span><span class="nm">${esc(e.name)}</span><span class="meta" style="display:block">${esc(exMeta(e))}</span></span><span class="check">${svg('check','i s')}</span></button>
      <button class="iconbtn sm plain info" data-act="exInfo" data-id="${esc(e.id)}" aria-label="Technika: ${esc(e.name)}">${svg('info','i s')}</button></div>`;
  });
  const b = $('#pickAddBtn'); if (b){ b.disabled = !s.sel.length; b.textContent = 'Dodaj' + (s.sel.length ? ' (' + s.sel.length + ')' : ''); }
}

