/* ====================== akcje ====================== */
const ACT = {
  openSettings(){ openSheet({type:'settings'}); },
  folderSwitch(){ openSheet({type:'folders'}); },
  folderOpen(el){
    const f = FOLDERS.find(x => x.id === el.dataset.id); if (!f) return;
    if (delStuck(f.id) && !(FOLDER && FOLDER.id === f.id)){
      if (ACTIVE){ toast('Najpierw zakończ albo odrzuć trening w toku.'); return; }   // E1-14: usuwanie tego konta zostało przerwane – proponujemy dokończenie
      openSheet({type:'confirm', title:`Dokończyć usuwanie konta „${f.name}”?`, danger:true, ok:'Dokończ usuwanie',
        text:'Poprzednie usuwanie tego konta zostało przerwane (np. zabrakło internetu), więc część danych mogła już zniknąć. Dokończyć usuwanie? Potwierdzisz je PIN-em.',
        run:() => { openSheet({type:'pin', id:f.id, name:f.name, del:true, err:'', busy:false}); setTimeout(() => $('#pin1')?.focus(), 80); },
        ok2:'Nie usuwaj, otwórz konto', run2:() => { delPendClear(f.id); clearSheets(); renderSheet(); requestFolder(f); }});
      return;
    }
    if (!(FOLDER && f.id === FOLDER.id) && activeBlocksSwitch()) return;
    if (FOLDER && f.id === FOLDER.id){ clearSheets(); renderSheet(); return; }
    clearSheets(); renderSheet(); requestFolder(f).then(() => { if (FOLDER && FOLDER.id === f.id){ if (location.hash !== '#trening') setHash('trening'); scrollTo(0, 0); } });
  },
  folderCreate(){
    const inp = $('#newfolder'); const name = (inp && inp.value || '').trim();
    if (!name){ toast('Wpisz imię albo nazwę konta.'); inp && inp.focus(); return; }
    if (activeBlocksSwitch()) return;
    const same = FOLDERS.find(f => norm(f.name) === norm(name));
    if (same){ toast(`Konto „${same.name}” już istnieje.`); clearSheets(); renderSheet(); requestFolder(same); return; }
    askPin({id:uid() + uid(), name}, true);
  },
  async pinGo(){
    const s = topSheet(); if (!s || s.type !== 'pin' || s.busy) return;
    const m = pinMode(s); if (m === 'wait' || m === 'nopin' || m === 'gone') return;
    const a0 = ($('#pin0')?.value || '').trim(), a = ($('#pin1')?.value || '').trim(), b = ($('#pin2')?.value || '').trim();
    const focusId = m === 'change' ? '#pin0' : '#pin1';
    const fail = msg => { s.busy = false; s.err = msg; renderSheet(); setTimeout(() => $(focusId)?.focus(), 50); };
    const NET = 'Nie udało się połączyć z kontem. Sprawdź internet i spróbuj ponownie.';
    // Komunikat po nieudanej próbie przez bramkę (pinCheck); cur = zła „obecny PIN” przy zmianie.
    const pinFail = (r, cur) => r.limit ? `Za dużo prób. Spróbuj za ${waitText(r.limit)}.`
      : r.clock ? 'Sprawdź datę i godzinę w telefonie (ustaw automatyczną) i spróbuj ponownie.'
      : r.nopin ? (m === 'del' ? 'To konto nie ma PIN-u. Najpierw kliknij „Ustaw PIN” w ustawieniach konta, potem je usuń.' : 'Nie udało się sprawdzić PIN-u. Poproś właściciela aplikacji o sprawdzenie tego konta.')
      : r.gone ? 'Tego konta już nie ma.'
      : r.net ? NET
      : r.legacy ? 'Zły PIN. Spróbuj jeszcze raz.'
      : r.left > 0 ? `${cur ? 'Zły obecny PIN' : 'Zły PIN'}. Pozostało prób: ${r.left}.`
      : `${cur ? 'Zły obecny PIN' : 'Zły PIN'}. Następna próba za ${waitText(r.waitMin || 1)}.`;
    if (m === 'change'){
      if (!/^\d{4}$/.test(a0) || !/^\d{4}$/.test(a) || !/^\d{4}$/.test(b)) return fail('PIN to dokładnie 4 cyfry.');
      if (a === a0) return fail('Nowy PIN musi różnić się od obecnego.');
      if (a !== b) return fail('PIN-y się różnią. Wpisz ten sam dwa razy.');
    } else {
      if (!/^\d{4}$/.test(a)) return fail('PIN to dokładnie 4 cyfry.');
      if (m !== 'enter' && m !== 'del' && a !== b) return fail('PIN-y się różnią. Wpisz ten sam dwa razy.');
    }
    if (!FB.uid) return fail('Brak połączenia z kontem. Sprawdź internet i spróbuj ponownie.');
    if (m === 'change' && navigator.onLine === false) return fail('Brak internetu. PIN można zmienić tylko z połączeniem – spróbuj, gdy będzie sieć.');
    if (m === 'enter' && activeBlocksSwitch()) return;
    s.busy = true; s.err = ''; renderSheet();
    const hash = await pinHash(s.id, a), now = Date.now();
    const fRef = FB.doc(FB.db, 'folders', s.id), mRef = FB.doc(FB.db, 'folders', s.id, 'members', FB.uid), pRef = FB.doc(FB.db, 'folders', s.id, 'secret', 'pin');
    const f = {id:s.id, name:s.name};
    let gen = 0;
    if (m === 'enter' || m === 'del'){
      // Próba przez bramkę (limit prób), potem wpis urządzenia – baza sama porównuje skrót z sekretem.
      const r = await pinCheck(s.id, hash);
      if (!r.ok) return fail(pinFail(r));
      if (m === 'del'){ ACT.folderDeleteGo(FOLDER && FOLDER.id === s.id ? FOLDER : f); return; }
      gen = r.gen || 0;
    } else if (m === 'change'){
      store.pinBusy = true;
      let keepBusy = false;
      try {
        const r = await pinCheck(s.id, await pinHash(s.id, a0));
        if (r.legacy) return fail('Zmiana PIN-u zadziała po aktualizacji aplikacji. Spróbuj później.');
        if (!r.ok) return fail(pinFail(r, true));
        const g = r.gen || 0, bt = FB.writeBatch(FB.db);
        bt.update(fRef, {gen:g + 1, updatedAt:now}); bt.update(pRef, {hash}); bt.set(mRef, {hash, at:now, gen:g + 1});
        const pendKey = `dz.pinPend.${s.id}`, cp = bt.commit();
        LS.set(pendKey, g + 1);   // zapis może dojść później z kolejki offline – watchFolders nie wyloguje wtedy własnego urządzenia
        let confirmed = true;
        try { await withTimeout(cp, 8000); } catch (e){ if (e && e.code === 'timeout') confirmed = false; else { LS.del(pendKey); throw e; } }
        if (!confirmed){
          // Brak odpowiedzi bazy: zapis czeka w kolejce. Nie mówimy „nie udało się” – pokazujemy, że zmiana nie jest jeszcze zatwierdzona, i czekamy dalej.
          keepBusy = true; s.wait = true; s.err = ''; renderSheet();
          cp.then(() => {
            LS.set(accKey(s.id), g + 1); LS.del(pendKey); store.pinBusy = false;
            if (topSheet() === s){ clearSheets(); renderSheet(); }
            toast('PIN zmieniony. Pozostałe urządzenia muszą podać nowy PIN.');
          }, e2 => {
            LS.del(pendKey); store.pinBusy = false; s.wait = false;
            const msg = e2 && e2.code === 'permission-denied' ? 'Nie udało się zmienić PIN-u. Odśwież stronę i spróbuj ponownie.' : NET;
            if (topSheet() === s) fail(msg); else toast(msg);
          });
          return;
        }
        LS.set(accKey(s.id), g + 1); LS.del(pendKey);
      } catch (e){
        return fail(e && e.code === 'permission-denied' ? 'Nie udało się zmienić PIN-u. Odśwież stronę i spróbuj ponownie.' : NET);
      } finally { if (!keepBusy) store.pinBusy = false; }
      clearSheets(); renderSheet(); toast('PIN zmieniony. Pozostałe urządzenia muszą podać nowy PIN.');
      return;
    } else {
      try {
        const bt = FB.writeBatch(FB.db);
        if (m === 'new'){ store.creating = true; bt.set(fRef, {name:s.name, createdAt:now, updatedAt:now, pin:true}); }
        else { gen = (FOLDERS.find(x => x.id === s.id) || {}).gen || 0; bt.update(fRef, {pin:true, updatedAt:now}); }
        bt.set(pRef, {hash}); bt.set(mRef, {hash, at:now, ...(gen ? {gen} : {})});
        await withTimeout(bt.commit());
      } catch (e){
        store.creating = false;
        if (e && e.code === 'permission-denied') return fail(m === 'set' ? 'Nie udało się ustawić PIN-u. Odśwież stronę i spróbuj ponownie.' : 'Nie udało się utworzyć konta.');
        return fail(NET);
      }
      store.creating = false;
    }
    LS.set(accKey(s.id), accVal(gen));
    if (m === 'set'){ clearSheets(); renderSheet(); toast('PIN ustawiony. Konto jest chronione.'); return; }
    if (m === 'new' && !FOLDERS.find(x => x.id === f.id)) FOLDERS = [...FOLDERS, {...f, pin:true}];
    clearSheets(); renderSheet(); openFolder(f); if (location.hash !== '#trening') setHash('trening'); scrollTo(0, 0);
    toast(m === 'enter' ? `Otwarto konto „${f.name}”.` : 'PIN ustawiony. Konto jest chronione.');
  },
  pinChange(){
    if (!FOLDER) return;
    openSheet({type:'pin', id:FOLDER.id, name:FOLDER.name, change:true, err:'', busy:false});
    $('#pin0')?.focus();
  },
  pinSetOwn(){
    if (!FOLDER) return;
    openSheet({type:'pin', id:FOLDER.id, name:FOLDER.name, setOwn:true, err:'', busy:false});
    $('#pin1')?.focus();
  },
  folderRename(){
    const name = ($('#rnfolder').value || '').trim(); if (!name || !FOLDER) return;
    FB.updateDoc(FB.doc(FB.db, 'folders', FOLDER.id), {name, updatedAt:Date.now()}).catch(() => toastErr('Nie udało się zmienić nazwy.'));
    FOLDER = {id:FOLDER.id, name}; LS.set('dz.folder', FOLDER); render(); renderSheet(); toast('Zmieniono nazwę.');
  },
  folderDelete(){
    if (ACTIVE){ toast('Najpierw zakończ albo odrzuć trening w toku.'); return; }
    const f = FOLDER, cur = FOLDERS.find(x => x.id === f.id);
    if (FIRE && cur && !cur.pin){
      confirmBox('Najpierw ustaw PIN', `Konto „${f.name}” nie ma PIN-u, a usunięcie konta wymaga potwierdzenia PIN-em. Ustaw PIN, a potem usuń konto.`, 'Ustaw PIN', () => ACT.pinSetOwn(), false);
      return;
    }
    confirmBox(`Usunąć konto „${f.name}”?`, 'Znikną wszystkie plany i cała historia treningów tej osoby, na wszystkich urządzeniach. Tej operacji nie można cofnąć. W następnym kroku potwierdzisz to PIN-em.', 'Dalej', () => {
      openSheet({type:'pin', id:f.id, name:f.name, del:true, err:'', busy:false});
      $('#pin1')?.focus();
    });
  },
  async folderDeleteGo(f){
      if (ACTIVE){ clearSheets(); renderSheet(); toast('Najpierw zakończ albo odrzuć trening w toku.'); return; }
      const pend = delPendAll()[f.id] || {};   // E1-14: kolejna próba po przerwanym usuwaniu – kody z poprzedniej próby też trzeba skasować (stanu konta może już nie być)
      // S i SESS należą do otwartego konta: bierzemy z nich kody i id treningów tylko, gdy to konto usuwamy; inaczej (ponawianie z innego konta) kody są ze znacznika, a treningi z zapytania niżej
      const own = !!(FOLDER && FOLDER.id === f.id);
      const ids = own ? SESS.map(x => x.id) : [];
      const codes = [...new Set([...(own ? S.plans.filter(p => p.share).map(p => p.share) : []), ...(Array.isArray(pend.codes) ? pend.codes : [])])];
      delPendSet(f.id, {name:f.name, codes, at:Date.now()});   // znacznik zdejmuje dopiero pełny sukces
      delRunning.add(f.id);   // trwa: nie jest to „przerwane usuwanie” (accGone, lista kont)
      if (own) closeFolder();   // inne otwarte konto zostaje otwarte
      clearSheets(); renderSheet(); render();
      try {
        // najpierw udostępnione kody (reguły wymagają jeszcze dostępu do konta)
        await Promise.all(codes.map(c => FB.deleteDoc(FB.doc(FB.db, 'shares', c)).catch(() => {})));
        const snap = await FB.getDocs(FB.collection(FB.db, 'folders', f.id, 'sessions'));
        await Promise.all([...new Set([...ids, ...snap.docs.map(d => d.id)])].map(id => FB.deleteDoc(FB.doc(FB.db, 'folders', f.id, 'sessions', id))));
        try { const ds = await FB.getDocs(FB.collection(FB.db, 'folders', f.id, 'diet')); await Promise.all(ds.docs.map(d => FB.deleteDoc(d.ref))); } catch {}
        await FB.deleteDoc(FB.doc(FB.db, 'folders', f.id, 'data', 'diet')).catch(() => {});
        await FB.deleteDoc(FB.doc(FB.db, 'folders', f.id, 'data', 'state'));
        // Folder, sekret PIN-u i bramka znikają w jednym zapisie (reguły: usunięcie konta wymaga świeżego żetonu z poprawnym PIN-em).
        const bt = FB.writeBatch(FB.db);
        bt.delete(FB.doc(FB.db, 'folders', f.id)); bt.delete(FB.doc(FB.db, 'folders', f.id, 'secret', 'pin')); bt.delete(FB.doc(FB.db, 'folders', f.id, 'secret', 'gate'));
        await bt.commit();
        if (FB.uid){
          await FB.deleteDoc(FB.doc(FB.db, 'folders', f.id, 'members', FB.uid)).catch(() => {});
          await FB.deleteDoc(FB.doc(FB.db, 'folders', f.id, 'tries', FB.uid)).catch(() => {});
        }
        accPurge(f.id, true);   // wszystko lokalne usuniętego konta: dostęp, treningi, dieta, znaczniki i każdy klucz dz.f.<id>.*
        ZP.accountKeys(f.id).forEach(k => LS.del(k));   // kolejka zapisu (.zq), lista niewysłanych treningów (.unsent) i stan (.state) usuniętego konta (pilnuje tego test 31 – accPurge robi to samo)
        delPendClear(f.id);
        toast('Usunięto konto.');
      } catch { toastErr('Usuwanie konta nie zostało dokończone. Wybierz je na liście kont i potwierdź usunięcie jeszcze raz (z internetem).'); }
      finally { delRunning.delete(f.id); render(); }
  },
  closeSheet(){ closeSheet(); },
  a2hsClose(){ $('#a2hs').hidden = true; LS.set('dz.a2hs', Date.now()); },
  bkRemClose(){ bkHideReminder(); },
  bkRemOpen(){ bkHideReminder(); openSheet({type:'settings'}); },
  confirmOk(){ const s = topSheet(); popSheet(); s.run(); renderSheet(); },
  confirmOk2(){ const s = topSheet(); if (!s || !s.run2) return; popSheet(); s.run2(); renderSheet(); },
  /* plany */
  newPlanOpen(){ openSheet({type:'newPlan'}); },
  npTemplates(){ clearSheets(); openSheet({type:'templates'}); },
  npCode(){ openShareImport(''); },
  newPlan(){ if (sheets.length){ clearSheets(); renderSheet(); } const p = {id:uid(), name:nextPlanName(), items:[]}; S.plans.push(p); ui.planId = p.id; ui.openItem = null; setHash('plany'); commit(); setTimeout(() => $('#pn-' + p.id)?.select(), 50); },
  openTemplates(){ openSheet({type:'templates'}); },
  tplAdd(el){ const t = TEMPLATES.find(q => q.id === el.dataset.id); if (!t) return; const ps = templatePlans(t); S.plans.push(...ps); commit(); clearSheets(); renderSheet(); ui.planId = null;
    if (location.hash !== '#trening') setHash('trening'); else render(); scrollTo(0, 0); toast(`Dodano ${ps.length} ${pl(ps.length, 'plan', 'plany', 'planów')}: ${t.name}. Wpisz swoje ciężary w edycji planu.`); },
  loadSample(){ S.plans.push(...samplePlans()); commit(); toast('Dodano plany „FBW A” i „FBW B”. Dopasuj ciężary w edycji planu.'); },
  planMove(el){ const p = planById(el.dataset.plan); move(S.plans, S.plans.indexOf(p), +el.dataset.dir); commit(); },
  editPlan(el){ ui.planId = el.dataset.plan; ui.openItem = null; if (ui.tab !== 'plany') setHash('plany'); else render(); scrollTo(0, 0); },
  closePlan(){ ui.planId = null; render(); },
  /* udostępnianie planu kodem */
  async planShare(el){
    const id = el.dataset.plan, p = planById(id); if (!p) return;
    if (p.share){ openSheet({type:'share', plan:id}); return; }
    if (!fireOn()){ toast('Udostępnianie działa po wejściu na konto.'); return; }
    if (!p.items.length){ toast('Najpierw dodaj ćwiczenia do tego planu.'); return; }
    if (!store.ready || shareBusy) return;
    shareBusy = true; toast('Tworzę kod…');
    try {
      let code = null;
      for (let k = 0; k < 5 && !code; k++){ const c = shareNewCode(); if (!(await FB.getDoc(FB.doc(FB.db, 'shares', c))).exists()) code = c; }
      if (!code) throw new Error('kod');
      const cur = planById(id); if (!cur) return;
      const d = sharePayload(cur);
      await FB.setDoc(FB.doc(FB.db, 'shares', code), d);
      const q = planById(id); if (!q) { FB.deleteDoc(FB.doc(FB.db, 'shares', code)).catch(() => {}); return; }
      q.share = code; shareSent.set(code, shareKey(d)); (shareKnown ||= new Set()).add(code);
      commit(); openSheet({type:'share', plan:id});
    } catch { toastErr('Nie udało się utworzyć kodu. Sprawdź internet i spróbuj ponownie.'); }
    finally { shareBusy = false; }
  },
  shareCopy(el){
    const p = planById(el.dataset.plan); if (!p || !p.share) return;
    try { navigator.clipboard.writeText(shareFmt(p.share)).then(() => toast('Skopiowano kod.'), () => toast('Zaznacz kod i skopiuj go ręcznie.')); } catch { toast('Zaznacz kod i skopiuj go ręcznie.'); }
  },
  shareSend(el){
    const p = planById(el.dataset.plan); if (!p || !p.share) return;
    const text = `Plan „${p.name || 'bez nazwy'}” do Dziennika siłowni. Kod: ${shareFmt(p.share)}`;
    if (navigator.share) navigator.share({title:'Plan treningowy', text, url:shareLink(p.share)}).catch(() => {});
    else { try { navigator.clipboard.writeText(text + '\n' + shareLink(p.share)).then(() => toast('Skopiowano kod i link.'), () => {}); } catch {} }
  },
  shareStop(el){
    const p = planById(el.dataset.plan); if (!p || !p.share) return;
    confirmBox('Przestać udostępniać?', `Kod ${shareFmt(p.share)} przestanie działać. Osoby, które już dodały ten plan, zachowają swoje kopie.`, 'Przestań', () => {
      const q = planById(p.id); if (q) delete q.share; clearSheets(); commit(); toast('Plan nie jest już udostępniany.');
    });
  },
  shareImpOpen(){ openShareImport(''); },
  async shareFind(){
    const s = topSheet(); if (!s || s.type !== 'shareImp' || s.busy) return;
    const inp = $('#shcode'); if (inp) s.code = shareClean(inp.value);
    s.d = null; s.err = '';
    if (!SHARE_RE.test(s.code)){ s.err = 'Kod ma 6 znaków (litery i cyfry), np. K7P-2QX.'; renderSheet(); return; }
    if (!FB.db){ s.err = 'Brak połączenia z kontem. Sprawdź internet.'; renderSheet(); return; }
    s.busy = true; renderSheet();
    let snap = null; try { snap = await FB.getDoc(FB.doc(FB.db, 'shares', s.code)); } catch {}
    s.busy = false;
    if (!snap) s.err = 'Nie udało się sprawdzić kodu. Sprawdź internet.';
    else if (!snap.exists()) s.err = 'Nie ma planu z tym kodem. Sprawdź, czy dobrze go przepisano – albo właściciel przestał go udostępniać.';
    else if (!(s.d = shareSanitize(snap.data()))) s.err = 'Ten plan jest pusty albo uszkodzony.';
    if (topSheet() === s) renderSheet();
  },
  shareAdd(){
    const s = topSheet(); if (!s || !s.d) return;
    if (!store.ready){ toast('Chwila, wczytuję Twoje plany…'); return; }
    const d = s.d, names = new Set(S.plans.map(p => p.name));
    let name = d.name || 'Plan';
    if (names.has(name)) name = d.from ? `${name} · ${d.from}` : name + ' (kopia)';
    for (let k = 2; names.has(name); k++) name = `${d.name || 'Plan'} (${k})`;
    const cp = shareCustomPlan(d);   // E2-15: ćwiczenie z kodu o zajętym id i innej treści dostaje nowe id, plan wskazuje na nowe
    for (const c of cp.add) S.custom.push(c);
    const p = {id:uid(), name:name.slice(0, 60), items:d.items.map(it => ({id:uid(), ...it, exId:cp.map.get(it.exId) || it.exId}))};
    S.plans.push(p); clearSheets(); renderSheet();
    ui.planId = p.id; ui.openItem = null; commit();
    if (location.hash !== '#plany') setHash('plany'); scrollTo(0, 0);
    toast(`Dodano plan „${p.name}”.`);
  },
  planDel(el){ const p = planById(el.dataset.plan); confirmBox('Usunąć plan?', `Plan „${p.name || 'bez nazwy'}” zniknie. Historia treningów zostanie.${p.share ? ` Kod ${shareFmt(p.share)} przestanie działać.` : ''}`, 'Usuń plan', () => { S.plans = S.plans.filter(x => x !== p); ui.planId = null; commit(); }); },
  toggleItem(el){ ui.openItem = ui.openItem === el.dataset.item ? null : el.dataset.item; render(); },
  itemMode(el){ const {it} = itemRef(el); const m = el.dataset.mode; if (it.mode === m) return; it.mode = m; it.sets = it.sets.map(s => m === 'time' ? {sec:30, kg:s.kg ?? null, ...warmFlag(s)} : {reps:10, kg:s.kg ?? null, ...warmFlag(s)}); commit(); },
  // F2: stuknięcie w numer serii w planie: rozgrzewka (R) <-> seria robocza
  psetWarm(el){ const {it} = itemRef(el), s = it && it.sets[+el.dataset.i]; if (!s) return; if (isWarm(s)) delete s.warm; else s.warm = true; commit(); },
  psetAdd(el){ const {it} = itemRef(el); if (it.sets.length >= MAX_SETS){ toast(`Maksymalnie ${MAX_SETS} serii w ćwiczeniu.`); return; } const l = workSets(it.sets).pop() || it.sets[it.sets.length - 1]; const n = l ? {...l} : it.mode === 'time' ? {sec:30, kg:null} : {reps:10, kg:null}; delete n.warm; it.sets.push(n); commit(); },
  psetDel(el){ const {it} = itemRef(el); if (it.sets.length <= 1){ toast('Ćwiczenie musi mieć co najmniej jedną serię.'); return; } it.sets.splice(+el.dataset.i, 1); commit(); },
  // w superserii przerwa jest wspólna (dłuższa z przerw grupy), więc − i + ustawiają ją wszystkim ćwiczeniom grupy (jak wRest w treningu)
  restStep(el){ const {p, it} = itemRef(el); if (!it) return; const f = el.dataset.f, i = p.items.indexOf(it), [a, b] = ssRange(p.items, i);
    const v = Math.max(0, Math.min(600, (b > a ? ssRest(p.items, i, f) : (it[f] ?? 0)) + +el.dataset.d));
    p.items.slice(a, b + 1).forEach(x => { x[f] = v; }); commit(); },
  itemMove(el){ const {p, it} = itemRef(el); const i = p.items.indexOf(it); if (moveBlock(p.items, i, +el.dataset.dir)) commit(); },
  setFreq(el){ S.settings.perWeek = +el.dataset.v; persist(); render(); },
  setTheme(el){ const v = el.dataset.v; try { if (v === 'auto') localStorage.removeItem('theme'); else localStorage.setItem('theme', v); } catch (e) {} applyTheme(v); $$('.th-seg button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === v)); },
  covAdd(el){ const p = planById(el.dataset.plan); if (!p) return; planAppend(p, newItem(el.dataset.id)); commit(); toast('Dodano do planu: ' + getEx(el.dataset.id).name); },
  itemSS(el){ const {p, it} = itemRef(el); it.ssNext = !it.ssNext; commit(); },
  orderApply(el){ const p = planById(el.dataset.plan); if (!p) return;
    // B6: superseria zostaje, gdy jej ćwiczenia po przestawieniu nadal stoją obok siebie w tej samej kolejności; reszta jest rozłączana (po ostrzeżeniu)
    const sorted = suggestOrder(p).sorted.map(x => x.it), old = p.items;
    const keep = sorted.map((x, k) => { const j = old.indexOf(x); return !!(x.ssNext && j >= 0 && old[j + 1] && sorted[k + 1] === old[j + 1]); });
    const lost = old.filter(x => x.ssNext && !keep[sorted.indexOf(x)]).length;
    const go = () => { const pl = planById(el.dataset.plan); if (!pl) return; pl.items = sorted; sorted.forEach((x, k) => { if (!keep[k]) x.ssNext = false; }); delete pl.orderOk; commit(); toast(lost ? 'Ułożono w sugerowanej kolejności. Superseria rozłączona.' : 'Ułożono ćwiczenia w sugerowanej kolejności'); };
    if (lost) confirmBox('Rozłączyć superserię?', 'Sugerowana kolejność rozdzieli ćwiczenia połączone w superserię. Połączenia, które się nie zmieniają, zostaną.', 'Ułóż i rozłącz', go, false);
    else go(); },
  orderKeep(el){ const p = planById(el.dataset.plan); if (!p) return; p.orderOk = orderSig(p); commit(); },
  orderShow(el){ const p = planById(el.dataset.plan); if (!p) return; delete p.orderOk; commit(); },
  orderWhy(){ ui.orderWhy = !ui.orderWhy; render(); },
  itemDel(el){ const {p, it} = itemRef(el); confirmBox('Usunąć ćwiczenie z planu?', getEx(it.exId).name, 'Usuń', () => { ssUnlink(p.items, p.items.indexOf(it)); p.items = p.items.filter(x => x !== it); commit(); }); },
  pickForPlan(el){ openSheet({type:'pick', target:{kind:'plan', plan:el.dataset.plan}, q:'', group:'', sel:[]}); },
  pickToggle(el){ const s = topSheet(); const id = el.dataset.id; s.sel = s.sel.includes(id) ? s.sel.filter(x => x !== id) : [...s.sel, id]; const row = el.closest('.pickrow'); row.classList.toggle('sel'); el.setAttribute('aria-pressed', s.sel.includes(id)); const b = $('#pickAddBtn'); b.disabled = !s.sel.length; b.textContent = 'Dodaj' + (s.sel.length ? ' (' + s.sel.length + ')' : ''); },
  pickGroup(el){ const s = topSheet(); s.group = el.dataset.g; $$('.chip', $('#sheet')).forEach(c => c.setAttribute('aria-pressed', c.dataset.g === s.group)); fillPickList(); },
  pickAdd(){
    const s = topSheet(); if (!s.sel.length) return;
    if (s.target.kind === 'plan'){ const p = planById(s.target.plan); s.sel.forEach(id => planAppend(p, newItem(id))); popSheet(); renderSheet(); commit(); toast(`Dodano ${s.sel.length} ${pl(s.sel.length,'ćwiczenie','ćwiczenia','ćwiczeń')}.`); }
    else if (s.target.kind === 'session'){
      popSheet(); const d = topSheet()?.edit, at = d ? d.ex.length : 0;
      if (d) s.sel.forEach(id => d.ex.push(sedNewEx(id)));
      renderSheet(); $$('#sheet .sed-ex')[at]?.scrollIntoView({block:'start'});
    }
    else { s.sel.forEach(id => ACTIVE.ex.push(newWorkoutEx(id))); saveActive(); popSheet(); renderSheet(); renderWorkout(); }
  },
  /* ćwiczenia */
  exGroup(el){ ui.exGroup = el.dataset.g; render(); },
  exOpen(el){ openSheet({type:'ex', id:el.dataset.id}); },
  exInfo(el){ openSheet({type:'ex', id:el.dataset.id, noAdd:true}); },
  animPlay(){ animSetPlaying(!AP.playing); },
  ytToggle(){ ytToggle(); },
  bmMode(el){
    const fig = el.closest('.bm-has3d'), d3 = el.dataset.m === '3d';
    bmPref = d3 ? '3d' : '2d'; try { localStorage.setItem('bmMode', bmPref); } catch (e) {}
    fig.querySelectorAll('[data-act="bmMode"]').forEach(b => b.setAttribute('aria-pressed', b === el));
    fig.querySelector('.bm3d').hidden = !d3; fig.querySelector('.bm-flat').hidden = d3;
    if (d3 && !fig.dataset.week) bm3dGo(fig); else bm3dMount();   // wybór „3D” to też stuknięcie
  },
  bm3dLoad(el){ bm3dGo(el.closest('.bm-has3d')); },
  bmView(el){ if (BM3.v) BM3.v.view(el.dataset.v); },
  ytRate(el){ if (!YP.ready) return; YP.p.setPlaybackRate(+el.dataset.r); el.parentNode.querySelectorAll('[data-act="ytRate"]').forEach(y => y.setAttribute('aria-pressed', y === el)); },
  ytSound(el){ if (!YP.ready) return; const on = el.getAttribute('aria-pressed') !== 'true'; on ? YP.p.unMute() : YP.p.mute(); el.setAttribute('aria-pressed', on); el.setAttribute('aria-label', on ? 'Wyłącz dźwięk' : 'Włącz dźwięk'); el.innerHTML = svg(on ? 'snd' : 'mute', 'i s'); if (on) YP.p.playVideo(); },
  animSlow(el){ AP.slow = !AP.slow; el.setAttribute('aria-pressed', AP.slow); },
  mediaToggle(el){ const f = el.closest('.media'); if (reduced){ const on = f.classList.toggle('show-b'); el.textContent = on ? 'Pokaż początek ruchu' : 'Pokaż koniec ruchu'; } else { const p = f.classList.toggle('paused'); el.textContent = p ? 'Odtwórz' : 'Zatrzymaj'; } },
  exAddToPlan(el){ openSheet({type:'addToPlan', id:el.dataset.id}); },
  addToPlanGo(el){ const p = planById(el.dataset.plan); planAppend(p, newItem(el.dataset.id)); persist(); clearSheets(); renderSheet(); render(); toast(`Dodano do: ${p.name || 'Plan bez nazwy'}`); },
  newPlanWith(el){ const p = {id:uid(), name:nextPlanName(), items:[newItem(el.dataset.id)]}; S.plans.push(p); persist(); clearSheets(); renderSheet(); ui.planId = p.id; setHash('plany'); render(); },
  customNew(){ openSheet({type:'custom', f:{name:'', group:ui.exGroup || GROUPS[0], equipment:'Maszyna', mode:'reps', primary:[], secondary:[], steps:'', tips:''}}); },
  customEdit(el){ const e = getEx(el.dataset.id); popSheet(); openSheet({type:'custom', editId:e.id, f:{name:e.name, group:e.group, equipment:e.equipment, mode:e.mode, primary:cfPicked(e.primary), secondary:cfPicked(e.secondary), steps:(e.steps || []).join('\n'), tips:(e.tips || []).join('\n')}}); },
  cfMode(el){ const s = topSheet(); s.f.mode = el.dataset.mode; $$('[data-act="cfMode"]').forEach(b => b.setAttribute('aria-pressed', b.dataset.mode === s.f.mode)); },
  cfMus(el){
    const s = topSheet(), r = el.dataset.r, m = el.dataset.m, other = r === 'primary' ? 'secondary' : 'primary';
    if (s.f[r].includes(m)) s.f[r] = s.f[r].filter(x => x !== m);
    else { s.f[r] = [...s.f[r], m]; s.f[other] = s.f[other].filter(x => x !== m); }   // mięsień jest albo główny, albo pomocniczy
    $$('#sheet [data-act="cfMus"]').forEach(b => b.setAttribute('aria-pressed', s.f[b.dataset.r].includes(b.dataset.m)));
    $('#sheet .cf-sum').textContent = cfMusSum(s.f);
  },
  customSave(){
    const s = topSheet(); const f = s.f; if (!f.name.trim()){ toast('Wpisz nazwę ćwiczenia.'); $('#cf-name')?.focus(); return; }
    const lines = t => String(t || '').split('\n').map(x => x.trim()).filter(Boolean);
    const data = {name:f.name.trim(), group:f.group, equipment:f.equipment, mode:f.mode, steps:lines(f.steps), tips:lines(f.tips), primary:cfPicked(f.primary), secondary:cfPicked(f.secondary), custom:true, level:''};
    if (s.editId){ Object.assign(S.custom.find(c => c.id === s.editId), data); }
    else S.custom.push({id:'c_' + uid(), ...data});
    popSheet(); renderSheet(); commit(); toast('Zapisano ćwiczenie.');
  },
  customDel(el){ const id = el.dataset.id; confirmBox('Usunąć własne ćwiczenie?', 'Zniknie też ze wszystkich planów. Historia treningów zostanie.', 'Usuń', () => { S.custom = S.custom.filter(c => c.id !== id); S.plans.forEach(p => { for (let k = p.items.length - 1; k >= 0; k--){ if (p.items[k].exId !== id) continue; if (!p.items[k].ssNext && k > 0) p.items[k - 1].ssNext = false; p.items.splice(k, 1); } }); clearSheets(); commit(); }); },
  /* historia */
  hist(el){ ui.hist = el.dataset.v; render(); },
  wkMore(){ ui.hist = 'tydzien'; if (location.hash !== '#historia') setHash('historia'); else render(); scrollTo(0, 0); },
  calDay(el){ openSheet({type:'day', key:el.dataset.day}); },
  progRange(el){ ui.progRange = el.dataset.v; render(); },
  calNav(el){ ui.calOff = Math.min(0, (ui.calOff || 0) + +el.dataset.d); render(); },
  sedOpen(){ const s = topSheet(), x = s && SESS.find(q => q.id === s.id); if (!x) return; s.edit = clone(x); s.edit.ex = (s.edit.ex || []).map(e => ({...e, sets:e.sets || []})); s.sig = sedSig(s.edit); s.orig = new Map(s.edit.ex.flatMap(e => e.sets.map(q => [q, String(sedSetSig(q))]))); renderSheet(); },
  sedCancel(){ const s = topSheet(); if (!s || !s.edit) return; if (sedDirty(s)) return sedAsk(() => sedDrop(s)); sedDrop(s); renderSheet(); },
  sedAddEx(){ if (topSheet()?.edit) openSheet({type:'pick', target:{kind:'session'}, q:'', group:'', sel:[], y:$('#sheet').scrollTop}); },
  manNew(){ openSheet({type:'manual', date:localDT(new Date().toISOString())}); },
  manGo(el){
    const s = topSheet(); if (!s || s.type !== 'manual') return;
    const at = new Date(s.date); if (!s.date || isNaN(at)){ toast('Wpisz datę i godzinę treningu.'); return; }
    if (at > new Date()){ toast('Data treningu nie może być w przyszłości.'); return; }
    const plan = el.dataset.plan ? planById(el.dataset.plan) : null, d = manualDraft(plan, at.toISOString());
    popSheet(); openSheet({type:'session', id:d.id, isNew:true, edit:d, sig:sedSig(d)});
  },
  histMore(){ ui.histN = (ui.histN || HIST_STEP) + HIST_STEP; render(); },
  sedSave(){ sessEditSave(); },
  sedAddSet(el){ const e = topSheet()?.edit?.ex[+el.dataset.i]; if (!e || e.sets.length >= MAX_SETS) return; const l = workSets(e.sets).pop() || e.sets[e.sets.length - 1];
    const n = l ? {...l} : sedEmptySet(e.mode); delete n.warm; e.sets.push(n); reSheet(); },
  // F2: stuknięcie w numer serii w edycji zapisanego treningu: rozgrzewka (R) <-> seria robocza
  sedWarm(el){ const q = topSheet()?.edit?.ex[+el.dataset.i]?.sets[+el.dataset.j]; if (!q) return; if (isWarm(q)) delete q.warm; else q.warm = true; reSheet(); },
  sedDelSet(el){ const e = topSheet()?.edit?.ex[+el.dataset.i]; if (!e) return; e.sets.splice(+el.dataset.j, 1); reSheet(); },
  sedDelEx(el){ const d = topSheet()?.edit; if (!d) return; d.ex.splice(+el.dataset.i, 1); reSheet(); },
  sessOpen(el){ openSheet({type:'session', id:el.dataset.id}); },
  sessDel(el){ const id = el.dataset.id; confirmBox('Usunąć trening z historii?', 'Tej operacji nie można cofnąć.', 'Usuń', async () => { clearSheets(); renderSheet(); await deleteSession(id); render(); }); },
  /* ustawienia */
  setStep(el){ const f = el.dataset.f; S.settings[f] = Math.max(0, Math.min(600, S.settings[f] + +el.dataset.d)); persist(); renderSheet(); },
  // Kopia w dwóch krokach: „Przygotuj kopię” (tu pobieramy z bazy wszystkie treningi i dni diety), potem „Zapisz kopię do pliku” / „Kopiuj” –
  // arkusz udostępniania i schowek na iPhonie działają tylko zaraz po stuknięciu, więc samo zapisywanie nie może czekać na pobieranie.
  async exportPrep(){
    const s = topSheet(); if (!s || s.type !== 'settings' || s.busy) return;
    s.busy = true; s.exp = ''; s.bk = null; bkRefresh(s);
    const days = clone(DAYS); let warn = '', sess = SESS;
    if (fireOn()){
      const fid = FOLDER.id;
      try { sess = await bkSessions(fid); }
      catch { warn += ` Nie udało się pobrać wszystkich treningów z bazy – kopia może być niepełna: są w niej treningi zapisane na tym urządzeniu (do ${SESS_LIMIT} najnowszych).`; }
      try {
        const snap = await bkGetDocs(FB.collection(FB.db, 'folders', fid, 'diet'));
        for (const d of snap.docs) if (dayKeyOk(d.id)){ const inc = normalizeDay(d.data()); days[d.id] = days[d.id] ? mergeDays(days[d.id], inc) : inc; }
      } catch { warn += ' Nie udało się pobrać wszystkich dni diety z konta – kopia może być niepełna: są w niej dni zapisane na tym urządzeniu.'; }
      if (!FOLDER || FOLDER.id !== fid){ s.busy = false; bkRefresh(s); return; }   // w trakcie pobierania zmieniono konto: nie podajemy kopii pod złym kontem
    }
    const nd = Object.keys(days).length;
    s.exp = JSON.stringify({app:'dziennik-silowni', v:1, exported:new Date().toISOString(), state:S, sessions:sess, diet:DIET, dietDays:days});
    s.bk = {sess, days};
    s.expInfo = `Kopia gotowa: ${sess.length} ${pl(sess.length, 'trening', 'treningi', 'treningów')}, ${nd} ${pl(nd, 'dzień', 'dni', 'dni')} diety.${warn}`;
    s.busy = false; bkRefresh(s);
  },
  exportCopy(){
    const s = topSheet(); if (!s || !s.exp) return;
    const ta = $('#exp');
    const fallback = () => { if (ta){ ta.focus(); ta.select(); } toast('Zaznaczyłem dane. Skopiuj je ręcznie.'); };
    try { navigator.clipboard.writeText(s.exp).then(() => toast('Skopiowano dane do schowka.'), fallback); } catch { fallback(); }
  },
  async exportFile(el){
    const s = topSheet(); if (!s || !s.exp) return;
    const what = el && el.dataset.what || 'kopia';
    const text = what === 'treningi' ? csvSessions(s.bk.sess) : what === 'dieta' ? csvDiet(s.bk.days) : s.exp;
    const r = await fileSave(bkFileName(what), text, what === 'kopia' ? 'application/json' : 'text/csv');
    if (r === 'cancel') return;
    if (what === 'kopia'){ const k = lsKey('bkAt'); if (k) LS.set(k, Date.now()); bkHideReminder(); bkRefresh(topSheet() === s ? s : null); }
    toast(r === 'shared' ? 'Gotowe. Plik trzymaj w bezpiecznym miejscu, np. na Dysku Google.' : 'Pobrano plik. Trzymaj go w bezpiecznym miejscu, np. na Dysku Google.');
  },
  exportReset(){ const s = topSheet(); if (s){ s.exp = ''; s.bk = null; bkRefresh(s); } },
  impPick(){ const f = $('#impfile'); if (f) f.click(); },
  importAsk(){ importFrom($('#imp').value); },
  /* trening */
  startPlan(el){
    const p = planById(el.dataset.plan);
    if (!p || !p.items.length){ toast('Najpierw dodaj ćwiczenia do tego planu.'); return; }
    audioUnlock();
    if (ACTIVE){
      const cur = ACTIVE.id, has = ACTIVE.ex.some(x => x.sets.some(q => q.done));
      openSheet({type:'confirm', title:'Masz trening w toku', danger:true, ok:'Odrzuć i zacznij nowy', run:() => { ACTIVE = null; startWorkoutFrom(p); },
        text:`„${ACTIVE.dayName}” nie jest zapisany. Rozpocząć nowy trening i odrzucić tamten?${has ? ' Możesz też zapisać tamten w historii i dopiero potem zacząć nowy.' : ''}`,
        ...(has ? {ok2:'Zapisz tamten i zacznij nowy', run2:() => {
          if (ACTIVE && ACTIVE.id === cur){ const sess = buildSession(); if (sess.ex.length) saveSession(sess); }
          ACTIVE = null; startWorkoutFrom(p); toast('Tamten trening zapisano w historii.'); }} : {})});
    }
    else startWorkoutFrom(p);
  },
  openWorkout(){ ui.showWorkout = true; audioUnlock(); requestWake(); renderWorkout(); },
  minWorkout(){ ui.showWorkout = false; releaseWake(); renderWorkout(); render(); },
  finishOpen(){ openSheet({type:'finish', upd:false}); },
  finishSave(){
    const s = buildSession(); if (!s.ex.length) return;
    const upd = $('#fin-upd')?.checked; const p = planById(ACTIVE.planId);
    if (upd && p){
      // tylko odhaczone serie, każda na swojej pozycji w planie; plan nie traci serii, nieodhaczone zostają bez zmian,
      // ćwiczenia dodane w trakcie treningu (bez itemId) i zamienione na inne (exId ≠ ćwiczeniu w planie) są pomijane;
      // pomijane jest też ćwiczenie, którego liczba serii w planie zmieniła się w trakcie treningu (pn = liczba przy starcie), bo pi mogłoby wskazać złą serię
      let changed = false;
      for (const x of ACTIVE.ex){
        const it = x.itemId && p.items.find(i => i.id === x.itemId); if (!it || it.exId !== x.exId || it.mode !== x.mode) continue;
        if (x.pn != null && it.sets.length !== x.pn) continue;
        const hasPi = x.sets.some(q => q.pi != null);   // pi = pozycja serii w planie (starsze treningi w toku: według kolejności)
        x.sets.forEach((q, j) => {
          const ps = q.done && it.sets[hasPi ? q.pi : j]; if (!ps) return;
          ps.kg = q.kg || null;
          if (isWarm(q)) ps.warm = true; else delete ps.warm;   // F2: znacznik rozgrzewki zmieniony w treningu trafia do planu razem z ciężarem
          // powtórzenia (sekundy w serii na czas) tylko w górę: cel w planie nie spada po słabszym dniu; ciężar zawsze
          const f = x.mode === 'time' ? 'sec' : 'reps', v = q[f] != null ? Math.round(q[f]) : null;
          if (v != null && (ps[f] == null || v > ps[f])){
            // seria bez celu bazowego (stary plan, nowo dodane ćwiczenie): zanim cel pójdzie w górę, dotychczasowy cel staje się bazowym –
            // inaczej podpowiedź oceniałaby komplet względem celu podniesionego po dobrym dniu (B4, poprawka po wdrożeniu)
            if (f === 'reps' && ps.reps != null && ps.bReps == null) ps.bReps = ps.reps;
            ps[f] = v;
          }
          changed = true;
        });
      }
      if (changed) persist();
    }
    saveSession(s); endWorkout(); openSheet({type:'summary', id:s.id});
  },
  discardAsk(){ confirmBox('Odrzucić trening?', 'Wpisane serie nie zostaną zapisane w historii.', 'Odrzuć trening', () => { endWorkout(); toast('Trening odrzucony.'); }); },
  toggleSet(el){
    audioUnlock(); const i = +el.dataset.i, j = +el.dataset.j; const x = ACTIVE.ex[i], s = x.sets[j];
    if (!s.done && x.mode !== 'time'){
      if (s.reps == null && s.tReps != null) s.reps = s.tReps;
      if (s.reps == null){   // puste pole powtórzeń: nie odhaczaj (inaczej zapisałoby się 0), podświetl pole
        const inp = $(`#w-${x.key}-${j}-reps`); toast('Wpisz liczbę powtórzeń.');
        if (inp){ inp.classList.add('bad'); inp.focus(); setTimeout(() => inp.classList.remove('bad'), 2500); }
        return;
      }
    }
    if (!s.done && resumeAsk(() => { if (wResolve(el)) ACT.toggleSet(el); })) return;
    s.done = !s.done;
    if (s.done){
      afterSetDone(i);
      if (x.mode !== 'time' && ACTIVE && S.settings.askRir !== false && !isWarm(s)){ ACTIVE.rirAsk = {key:x.key, j}; ui.rirAt = Date.now(); }   // F2: po rozgrzewce bez pytania o zapas
    } else {
      delete s.rir; if (ACTIVE.timer && ACTIVE.timer.kind === 'rest' && ACTIVE.timer.focus === i) ACTIVE.timer = null;
      if (ACTIVE.rirAsk && ACTIVE.rirAsk.key === x.key) ACTIVE.rirAsk = null;   // cofnięte odhaczenie: pytanie o zapas znika
      if (!x.sets.some(q => q.done)) delete x.firstAt;
    }
    if (ACTIVE){ saveActive(); renderWorkout(); }
  },
  // F2: stuknięcie w numer serii w treningu: rozgrzewka (R) <-> seria robocza; rozgrzewka nie ma zapasu i nie liczy się do statystyk
  wWarm(el){ const j = +el.dataset.j, x = ACTIVE.ex[+el.dataset.i], s = x && x.sets[j]; if (!s) return;
    if (isWarm(s)) delete s.warm;
    else { s.warm = true; delete s.rir; if (ACTIVE.rirAsk && ACTIVE.rirAsk.key === x.key && ACTIVE.rirAsk.j === j) ACTIVE.rirAsk = null; }
    saveActive(); renderWorkout(); },
  wRir(el){ if (Date.now() - (ui.rirAt || 0) < RIR_GUARD_MS) return;   // tuż po pojawieniu się pytania stuknięcia są ignorowane (E5-01)
    const x = ACTIVE.ex[+el.dataset.i], s = x && x.sets[+el.dataset.j], v = +el.dataset.v; if (!s || !s.done) return; if (s.rir === v) delete s.rir; else s.rir = v; saveActive(); renderWorkout(); },
  wStep(el){
    const i = +el.dataset.i, f = el.dataset.f, d = +el.dataset.d, x = ACTIVE.ex[i], j = nextWorkSet(x); if (j < 0) return;
    const s = x.sets[j], base = +(s[f] ?? (f === 'reps' ? s.tReps : f === 'sec' ? s.tSec : null) ?? 0);
    const step = f === 'kg' ? kgStep(x.exId, d < 0 ? base - 0.01 : base) : f === 'sec' ? 5 : 1;
    const v = Math.min(LIM[f], Math.max(0, Math.round((base + d * step) * 100) / 100));
    x.sets.forEach((q, k) => { if (k >= j && !q.done && !isWarm(q)) q[f] = v; });   // jak przy wpisywaniu: ta i kolejne niezrobione (F2: bez rozgrzewek)
    saveActive(); renderWorkout();
  },
  startWork(el){
    audioUnlock(); const i = +el.dataset.i, j = +el.dataset.j; const s = ACTIVE.ex[i].sets[j];
    if (resumeAsk(() => { if (wResolve(el)) ACT.startWork(el); })) return;
    const sec = s.sec ?? s.tSec ?? 30; s.sec = sec;
    startTimer('work', sec, 'Seria w toku', i, {i, j}); saveActive(); renderWorkout();
  },
  stopWork(){
    const T = ACTIVE.timer; if (!T || T.kind !== 'work') return;
    const s = ACTIVE.ex[T.i]?.sets[T.j];
    if (!s){ ACTIVE.timer = null; saveActive(); renderWorkout(); return; }   // serii już nie ma (usunięta, zamieniona): zdejmij pasek
    const now = Date.now(); T.fired = true; s.done = true;
    if (now >= T.endsAt + WORK_GRACE_MS){ s.sec = T.total; afterSetDone(T.i, T.endsAt); }   // okno po celu minęło, zanim tick zdążył (np. wstrzymana karta): jak samoczynny koniec
    else { s.sec = Math.min(LIM.sec, Math.max(1, Math.round((now - (T.endsAt - T.total * 1000)) / 1000))); afterSetDone(T.i); }   // F3: faktyczny czas, także dłuższy niż cel
    saveActive(); renderWorkout();
  },
  // „Ustaw” z podpowiedzi: ciężary seria po serii (data-kg = lista dla kolejnych serii; puste = serii nie ruszamy)
  wProg(el){ const x = ACTIVE.ex[+el.dataset.i], list = el.dataset.kg.split(',').map(v => v === '' ? null : +v), set = [];
    x.sets.forEach((s, j) => { if (!s.done && !isWarm(s) && list[j] != null){ s.kg = list[j]; set.push(list[j]); } }); saveActive(); renderWorkout(); if (!set.length) return;
    toast(set.every(v => v === set[0]) ? 'Ustawiono ' + fmtN(set[0]) + ' kg w pozostałych seriach.' : 'Ustawiono ' + set.map(v => fmtN(v)).join(' / ') + ' kg w pozostałych seriach.'); },
  wNoteOpen(el){ const x = ACTIVE.ex[+el.dataset.i]; if (x.wnote == null) x.wnote = ''; ui.wNote = x.key; ui.wMenu = null; saveActive(); renderWorkout(); const ta = $(`#wex-${x.key} .wnote`); if (ta) ta.focus(); },
  wAddSet(el){ const x = ACTIVE.ex[+el.dataset.i]; if (x.sets.length >= MAX_SETS){ toast(`Maksymalnie ${MAX_SETS} serii w ćwiczeniu.`); return; } const l = workSets(x.sets).pop() || x.sets[x.sets.length - 1] || {}; x.sets.push({tReps:l.tReps ?? null, ...(l.tBase != null ? {tBase:l.tBase} : {}), tKg:l.tKg ?? null, tSec:l.tSec ?? null, reps:l.reps ?? null, kg:l.kg ?? null, sec:l.sec ?? null, done:false}); saveActive(); renderWorkout(); },
  wDelSet(el){
    const x = ACTIVE.ex[+el.dataset.i]; if (x.sets.length <= 1) return; let k = -1; for (let n = x.sets.length - 1; n >= 0; n--) if (!x.sets[n].done){ k = n; break; }
    const at = k < 0 ? x.sets.length - 1 : k, T = ACTIVE.timer;
    if (T && T.kind === 'work' && ACTIVE.ex[T.i] === x){ if (T.j === at) ACTIVE.timer = null; else if (T.j > at) T.j--; }   // usunięta seria na czas: zatrzymaj jej odliczanie
    x.sets.splice(at, 1); saveActive(); renderWorkout(); },
  // w superserii pokazana (dłuższa) przerwa jest wspólna, więc − i + ustawiają ją wszystkim jej ćwiczeniom w tym treningu
  wRest(el){ const i = +el.dataset.i, [a, b] = ssRange(ACTIVE.ex, i), v = Math.max(0, Math.min(600, ssRest(ACTIVE.ex, i) + +el.dataset.d));
    ACTIVE.ex.slice(a, b + 1).forEach(x => { x.rest = v; }); saveActive(); renderWorkout(); },
  wMenu(el){ const k = ACTIVE.ex[+el.dataset.i].key; ui.wMenu = ui.wMenu === k ? null : k; renderWorkout(); },
  wOpenCard(el){ const k = ACTIVE.ex[+el.dataset.i].key; ui.wOpen = ui.wOpen || {}; ui.wOpen[k] = !ui.wOpen[k]; renderWorkout(); },
  // „Pomiń” = zrób później: ćwiczenie (z całą superserią) zamienia się miejscem z następnym niezrobionym
  wSkip(el){
    const L = ACTIVE.ex, i = +el.dataset.i, [a, b] = ssRange(L, i), x = L[i]; ui.wMenu = null;
    let c = b + 1; while (c < L.length && !L.slice(c, ssRange(L, c)[1] + 1).some(exOpen)) c = ssRange(L, c)[1] + 1;
    if (c >= L.length){ toast('To ostatnie ćwiczenie do zrobienia, nie ma go za czym przesunąć.'); renderWorkout(); return; }
    const d = ssRange(L, c)[1], T = ACTIVE.timer;
    const fKey = T && T.focus != null ? L[T.focus]?.key : null, wKey = T && T.kind === 'work' ? L[T.i]?.key : null;
    const grp = L.slice(a, b + 1), next = L.slice(c, d + 1);
    ACTIVE.ex = [...L.slice(0, a), ...L.slice(b + 1, c), ...next, ...grp, ...L.slice(d + 1)];
    if (wKey && grp.some(y => y.key === wKey)) ACTIVE.timer = null;   // trwała seria na czas tego ćwiczenia: przerywamy
    else if (T){
      if (wKey) T.i = ACTIVE.ex.findIndex(y => y.key === wKey);
      if (fKey && grp.some(y => y.key === fKey)){ T.focus = ACTIVE.ex.indexOf(next[0]); if (T.kind === 'rest' && /^Przerwa · następne/.test(T.label || '')) T.label = 'Przerwa · następne: ' + getEx(next[0].exId).name; }
      else if (fKey) T.focus = ACTIVE.ex.findIndex(y => y.key === fKey);
    }
    if (ACTIVE.focusKey && grp.some(y => y.key === ACTIVE.focusKey)) ACTIVE.focusKey = null;
    if (ui.wOpen) grp.forEach(y => delete ui.wOpen[y.key]);
    saveActive(); renderWorkout(); toast(getEx(x.exId).name + ': przesunięte, teraz ' + getEx(next[0].exId).name + '.');
  },
  wUnskip(el){ const x = ACTIVE.ex[+el.dataset.i]; delete x.skip; saveActive(); renderWorkout(); },
  wSS(el){ const x = ACTIVE.ex[+el.dataset.i]; x.ssNext = !x.ssNext; ui.wMenu = null; saveActive(); renderWorkout(); },
  wSwap(el){ const x = ACTIVE.ex[+el.dataset.i]; ui.wMenu = null; openSheet({type:'swap', ctx:'w', key:x.key, exId:x.exId}); },
  itemSwap(el){ const {p, it} = itemRef(el); openSheet({type:'swap', ctx:'p', plan:p.id, item:it.id, exId:it.exId}); },
  swapDo(el){
    const s = topSheet(), id = el.dataset.id, e = getEx(id), t = e.mode === 'time';
    if (s.ctx === 'w'){
      const x = ACTIVE.ex.find(q => q.key === s.key); if (!x) return;
      const T = ACTIVE.timer; if (T && T.kind === 'work' && ACTIVE.ex[T.i] === x) ACTIVE.timer = null;   // odliczanie serii starego ćwiczenia nie może odhaczyć serii zamiennika
      x.exId = id; x.mode = t ? 'time' : 'reps'; x.wnote = x.wnote || null; delete x.fromPlan;
      const last = cardPick(x)(lastFor(id));
      x.sets.forEach((q, j) => { if (q.done) return; const wj = workCount(x.sets.slice(0, j)); q.kg = last && !isWarm(q) && last.sets[wj] ? last.sets[wj].kg ?? null : null; if (t){ q.sec = q.sec ?? q.tSec ?? 30; } else { q.reps = q.reps ?? q.tReps ?? 10; } });
      saveActive(); popSheet(); renderSheet(); renderWorkout();
    } else {
      const p = planById(s.plan), it = p && p.items.find(q => q.id === s.item); if (!it) return;
      if (it.exId !== id) delete it.kgAt;   // ręcznie wpisany ciężar dotyczył poprzedniego ćwiczenia
      it.exId = id; if ((it.mode === 'time') !== t){ it.mode = t ? 'time' : 'reps'; it.sets = it.sets.map(q => t ? {sec:30, kg:null, ...warmFlag(q)} : {reps:10, kg:null, ...warmFlag(q)}); }
      popSheet(); renderSheet(); commit();
    }
    toast('Zamieniono na: ' + e.name);
  },
  wMove(el){ const i = +el.dataset.i, T = ACTIVE.timer;
    const fKey = T && T.focus != null ? ACTIVE.ex[T.focus]?.key : null, wKey = T && T.kind === 'work' ? ACTIVE.ex[T.i]?.key : null;
    if (!moveBlock(ACTIVE.ex, i, +el.dataset.dir)) return;
    if (fKey) T.focus = ACTIVE.ex.findIndex(x => x.key === fKey); if (wKey) T.i = ACTIVE.ex.findIndex(x => x.key === wKey);
    saveActive(); renderWorkout(); },
  wDelEx(el){
    const x0 = ACTIVE.ex[+el.dataset.i]; if (!x0) return; const key = x0.key, name = getEx(x0.exId).name;
    // ćwiczenie szukamy po kluczu w chwili potwierdzenia (lista mogła się przestawić); gdy go już nie ma, nic się nie dzieje
    confirmBox('Usunąć ćwiczenie z treningu?', name + ' zniknie z dzisiejszego treningu. Plan się nie zmieni.', 'Usuń', () => {
      if (!ACTIVE) return; const i = ACTIVE.ex.findIndex(q => q.key === key); if (i < 0) return; const x = ACTIVE.ex[i];
      // timer: usunięcie ćwiczenia, którego nie dotyczy, nie rusza odliczania; numery w timerze przestawiamy po kluczu ćwiczenia (jak w wMove)
      const T = ACTIVE.timer, fKey = T && T.focus != null ? ACTIVE.ex[T.focus]?.key : null, wKey = T && T.kind === 'work' ? ACTIVE.ex[T.i]?.key : null;
      ssUnlink(ACTIVE.ex, i); ACTIVE.ex.splice(i, 1);
      if (T){
        if (wKey === x.key) ACTIVE.timer = null;   // seria na czas usuwanego ćwiczenia: stop
        else {
          if (wKey) T.i = ACTIVE.ex.findIndex(y => y.key === wKey);
          if (fKey === x.key){   // przerwa przed usuniętym ćwiczeniem: idzie dalej z następnym niezrobionym, a gdy go nie ma – koniec
            let k = ACTIVE.ex.findIndex((y, n) => n >= i && exOpen(y)); if (k < 0) k = ACTIVE.ex.findIndex(y => exOpen(y));
            if (k < 0) ACTIVE.timer = null; else T.focus = k;
          } else if (fKey) T.focus = ACTIVE.ex.findIndex(y => y.key === fKey);
        }
      }
      ui.wMenu = null; if (ui.wOpen) delete ui.wOpen[x.key]; if (ACTIVE.rirAsk && ACTIVE.rirAsk.key === x.key) ACTIVE.rirAsk = null; if (ACTIVE.focusKey === x.key) ACTIVE.focusKey = null;
      saveActive(); renderWorkout(); toast(name + ': usunięte z treningu.'); }); },
  wAddEx(){ openSheet({type:'pick', target:{kind:'workout'}, q:'', group:'', sel:[]}); },
  tbStart(){ audioUnlock(); const i = Math.max(0, curIndex()); const x = ACTIVE.ex[i]; startTimer('rest', x ? ssRest(ACTIVE.ex, i) : S.settings.restSet, 'Przerwa', i); saveActive(); updateTimer(); },
  tbAdj(el){ const T = ACTIVE.timer; if (!T) return; T.endsAt += +el.dataset.d * 1000; T.total = Math.max(1, T.total + +el.dataset.d); if (T.endsAt <= Date.now()){ T.fired = true; ACTIVE.timer = null; } saveActive(); updateTimer(); },
  tbSkip(){ const T = ACTIVE.timer; ACTIVE.timer = null; saveActive(); renderWorkout(); if (T){ const x = ACTIVE.ex[T.focus]; const c = x && $('#wex-' + x.key); if (c) c.scrollIntoView({behavior:reduced ? 'auto' : 'smooth', block:'start'}); } },
};
// zmiana w serii idzie do WSZYSTKICH serii niżej (nie do wyższych): plan 60/70/80, wpisane 65 w serii 1 → 65/65/65, wpisane 75 w serii 2 → 65/75/75.
// `fill(k)` zwraca true, gdy serię k wolno nadpisać (w treningu odhaczone zostają); `put(k, v)` ustawia wartość serii; pole w DOM odświeża `inp(k)`
function fillDown(n, j, f, v, put, inp, can){
  for (let k = j + 1; k < n; k++){
    if (can && !can(k)) continue;
    put(k, v); const el = inp(k); if (el && el !== document.activeElement) el.value = f === 'kg' ? fmtN(v) : (v ?? '');
  }
}
function limitInput(t){
  const f = t.dataset.f, v = num(t.value); let c = clampV(f, v);
  if (v != null && c !== v){ t.value = fmtN(c);
    if (v < 0) toast(f === 'kg' ? 'Ciężar nie może być ujemny.' : f === 'sec' ? 'Czas nie może być ujemny.' : 'Liczba powtórzeń nie może być ujemna.');   // E5-14: osobny komunikat poniżej zera
    else toast(f === 'kg' ? `Maksymalnie ${LIM.kg} kg.` : f === 'sec' ? `Maksymalnie ${LIM.sec} s.` : `Maksymalnie ${LIM.reps} powtórzeń.`); }
  if (c != null && f !== 'kg'){ const r = Math.round(c); if (r !== c){ c = r; t.value = String(r); } }   // powtórzenia i sekundy tylko całkowite (8,5 → 9)
  if (f === 'kg' && c === 0) c = null;   // 0 kg = puste pole (masa ciała)
  return c;
}
const BIND = {
  exq(t){ ui.exQ = t.value; fillExList(); },
  exeq(t){ ui.exEquip = t.value; fillExList(); },
  pickq(t){ topSheet().q = t.value; fillPickList(); },
  planName(t){ const p = planById(t.dataset.plan); if (p){ p.name = t.value; persist(); } },
  pset(t){ const {it} = itemRef(t); if (!it) return; const si = +t.dataset.i, f = t.dataset.f, v = limitInput(t);
    // B4: tylko ręczne wpisanie w edytorze planu ustawia cel bazowy powtórzeń (do podpowiedzi) i kgAt (od kiedy ciężar z planu wygrywa z ostatnim treningiem)
    const put = (k, w) => { const q = it.sets[k]; q[f] = w; if (f === 'reps'){ if (w == null) delete q.bReps; else q.bReps = w; } };
    // F2: rozgrzewka nie przenosi wartości na kolejne serie, nie przyjmuje ich od serii roboczych i nie ustawia kgAt (dotyczy ciężarów serii roboczych)
    const warm = isWarm(it.sets[si]); put(si, v); if (f === 'kg' && !warm) it.kgAt = Date.now();
    if (!warm) fillDown(it.sets.length, si, f, v, put, k => document.getElementById(`ps-${it.id}-${k}-${f}`), k => !isWarm(it.sets[k])); persist();
    const m = $(`.item-h[data-item="${CSS.escape(String(it.id))}"] .meta`); if (m){ const {p} = itemRef(t); m.textContent = setsSummary(it, !!ssPos(p.items, p.items.indexOf(it))); } },
  note(t){ const {it} = itemRef(t); if (it){ it.note = t.value; persist(); } },
  sedSet(t){ const e = topSheet()?.edit?.ex[+t.dataset.i], j = +t.dataset.j, f = t.dataset.f; if (!e || !e.sets[j]) return; const v = limitInput(t); e.sets[j][f] = v;
    if (!isWarm(e.sets[j])) fillDown(e.sets.length, j, f, v, (k, w) => { e.sets[k][f] = w; }, k => document.querySelector(`input[data-bind="sedSet"][data-i="${t.dataset.i}"][data-j="${k}"][data-f="${f}"]`), k => !isWarm(e.sets[k])); },
  sedNote(t){ const e = topSheet()?.edit?.ex[+t.dataset.i]; if (e) e.note = t.value.trim(); },
  sedMeta(t){ const d = topSheet()?.edit; if (!d) return;
    if (t.dataset.f === 'date'){ const v = new Date(t.value); if (!isNaN(v)) d.date = v.toISOString(); }
    else { const m = num(t.value); if (m != null) d.dur = Math.max(0, Math.min(600, Math.round(m))) * 60; else if (topSheet().isNew && !t.value.trim()) d.dur = 0; } },
  manDate(t){ const s = topSheet(); if (s) s.date = t.value; },
  wnote(t){ const x = ACTIVE?.ex[+t.dataset.i]; if (!x) return; x.wnote = t.value; saveActive(); },
  wset(t){ const i = +t.dataset.i; const s = ACTIVE?.ex[i]?.sets[+t.dataset.j]; if (!s) return; const f = t.dataset.f, x = ACTIVE.ex[i], j = +t.dataset.j;
    // ciężar / powtórzenia / sekundy od razu we WSZYSTKICH kolejnych, jeszcze niezrobionych seriach (zmiana w serii 1 → zmienia się wszystko niżej;
    // zmiana w serii 2 nie rusza serii 1). Odhaczone serie zostają, jak były, także gdy zmieniasz serię już odhaczoną.
    s[f] = limitInput(t); saveActive();
    if (!isWarm(s)) fillDown(x.sets.length, j, f, s[f], (k, w) => { x.sets[k][f] = w; }, k => $(`#w-${x.key}-${k}-${f}`), k => !x.sets[k].done && !isWarm(x.sets[k])); saveActive();   // F2: rozgrzewka nie przenosi wartości na kolejne serie ani ich nie przyjmuje
    // pasek „Szybka zmiana” pokazuje najbliższą niezrobioną serię: odśwież liczbę na bieżąco
    const nj = nextWorkSet(x), qb = $(`#wex-${x.key} .qstep [data-qf="${f}"]`);
    if (qb && nj >= 0){ const v = x.sets[nj][f] ?? (f === 'reps' ? x.sets[nj].tReps : f === 'sec' ? x.sets[nj].tSec : null); qb.textContent = v != null ? (f === 'kg' ? fmtN(v) : v) : '–'; }
    if (f === 'kg'){ const p = $(`[data-plates="${i}"]`); if (p) p.outerHTML = platesHTML(i); } },
  progEx(t){ ui.progEx = t.value; render(); },
  setting(t){ const f = t.dataset.f; S.settings[f] = t.type === 'checkbox' ? t.checked : num(t.value); persist(); },
  cf(t){ topSheet().f[t.dataset.f] = t.value; },
  finUpd(t){ topSheet().upd = t.checked; },
};
/* ---------- przesunięcie planu w lewo: przycisk „Usuń” (z potwierdzeniem) ---------- */
const SW = {el:null, x0:0, y0:0, dx:0, on:false, id:null, open:null, eat:false};
const SW_W = 88;
function swSet(el, x){ el.querySelector('.sw-in').style.transform = x ? `translateX(${x}px)` : ''; }
function swClose(){ if (SW.open && SW.open.isConnected) swSet(SW.open, 0); SW.open = null; }
document.addEventListener('pointerdown', e => {
  const el = e.target.closest('.sw'); if (!el || e.target.closest('.sw-del') || (e.pointerType === 'mouse' && e.button !== 0)) return;
  SW.el = el; SW.x0 = e.clientX; SW.y0 = e.clientY; SW.dx = 0; SW.on = false; SW.id = e.pointerId;
});
document.addEventListener('pointermove', e => {
  if (!SW.el || e.pointerId !== SW.id) return;
  const dx = e.clientX - SW.x0, dy = e.clientY - SW.y0;
  if (!SW.on){
    if (Math.abs(dy) > 10 && Math.abs(dy) > Math.abs(dx)){ SW.el = null; return; }   // przewijanie w pionie
    if (Math.abs(dx) < 10) return;
    SW.on = true; SW.el.classList.add('drag'); if (SW.open && SW.open !== SW.el) swClose();
  }
  const base = SW.open === SW.el ? -SW_W : 0;
  SW.dx = Math.max(-SW_W - 30, Math.min(0, base + dx));
  swSet(SW.el, SW.dx);
});
const swEnd = e => {
  if (!SW.el || e.pointerId !== SW.id) return;
  const el = SW.el; SW.el = null;
  if (!SW.on) return;
  el.classList.remove('drag'); SW.eat = true; setTimeout(() => SW.eat = false, 350);
  if (SW.dx < -SW_W / 2){ swSet(el, -SW_W); SW.open = el; el.querySelector('.sw-del').tabIndex = 0; el.querySelector('.sw-del').removeAttribute('aria-hidden'); }
  else { swSet(el, 0); if (SW.open === el) SW.open = null; }
};
document.addEventListener('pointerup', swEnd);
document.addEventListener('pointercancel', swEnd);
// po przesunięciu nie otwieraj planu; stuknięcie gdziekolwiek (poza „Usuń”) zamyka odsłonięty przycisk
document.addEventListener('click', e => {
  if (SW.eat){ SW.eat = false; if (!e.target.closest('.sw-del')){ e.preventDefault(); e.stopPropagation(); return; } }
  if (SW.open && !SW.open.isConnected) SW.open = null;
  if (!SW.open) return;
  if (e.target.closest('.sw-del')){ SW.open = null; return; }   // „Usuń” → okno potwierdzenia
  e.preventDefault(); e.stopPropagation(); swClose();
}, true);
// przyciski i pola nakładki treningu niosą klucz ćwiczenia (data-wk): numer pozycji liczymy z klucza w chwili kliknięcia (lista mogła się przestawić),
// a gdy ćwiczenia już nie ma, nic nie robimy
function wResolve(t){
  const k = t.dataset && t.dataset.wk; if (!k) return true;
  const i = ACTIVE ? ACTIVE.ex.findIndex(x => x.key === k) : -1; if (i < 0) return false;
  t.dataset.i = String(i); return true;
}
document.addEventListener('click', e => {
  const t = e.target.closest('[data-act]'); if (!t || t.disabled) return;
  const fn = ACT[t.dataset.act]; if (fn){ e.preventDefault(); if (!wResolve(t)) return; fn(t, e); }
});
const onBind = e => { const t = e.target; if (t.dataset && t.dataset.bind && BIND[t.dataset.bind]){ if (e.type === 'change' && t.type !== 'checkbox' && t.tagName !== 'SELECT') return; if (e.type === 'input' && (t.type === 'checkbox' || t.tagName === 'SELECT')) return; if (!wResolve(t)) return; BIND[t.dataset.bind](t, e); } };
document.addEventListener('input', onBind);
document.addEventListener('change', onBind);
// plik kopii wybrany w Ustawieniach: czytamy go i przechodzimy do zwykłego potwierdzenia przywracania
document.addEventListener('change', async e => {
  const t = e.target; if (!t || t.id !== 'impfile' || !t.files || !t.files[0]) return;
  const f = t.files[0]; t.value = '';
  if (f.size > 100e6){ toast('Ten plik jest za duży na kopię danych.'); return; }
  let text = ''; try { text = await f.text(); } catch { toast('Nie udało się odczytać pliku.'); return; }
  importFrom(text);
});
// pola liczbowe (serie w treningu i w planie): po stuknięciu puste, stara wartość jako szara podpowiedź.
// iPhone stawia kursor za liczbą, więc cyfry się doklejały. Wyjście bez żadnego naciśnięcia klawisza = wraca stara wartość, bez zdarzenia
// input (nic się nie zmienia, także w kolejnych seriach). Skasowanie (był klawisz, pole puste) zostawia puste pole = brak ciężaru / powtórzeń.
const CLEAR_SEL = 'input[data-bind="wset"], input[data-bind="pset"], input[data-bind="sedSet"]';
document.addEventListener('focusin', e => {
  const t = e.target; if (!t.matches || !t.matches(CLEAR_SEL) || t.dataset.old != null || t.value === '') return;
  t.dataset.old = t.value; t.dataset.ph = t.placeholder; t.placeholder = t.value; t.value = ''; delete t.dataset.typed;
});
// „naciśnięcie klawisza” w polu, które właśnie wyczyściło focusin: znak, Backspace/Delete (puste pole nie wysyła wtedy input), wklejenie
const markTyped = e => { const t = e.target; if (t && t.dataset && t.dataset.old != null) t.dataset.typed = '1'; };
document.addEventListener('beforeinput', markTyped);
document.addEventListener('input', markTyped);
document.addEventListener('keydown', e => { if (!e.ctrlKey && !e.metaKey && (e.key === 'Backspace' || e.key === 'Delete' || e.key === 'Unidentified' || e.key === 'Process' || (typeof e.key === 'string' && e.key.length === 1))) markTyped(e); });   // e.key bywa undefined (autouzupełnianie Chrome)
document.addEventListener('focusout', e => {
  const t = e.target; if (!t.matches || !t.matches(CLEAR_SEL) || t.dataset.old == null) return;
  const old = t.dataset.old, typed = t.dataset.typed; t.placeholder = t.dataset.ph; delete t.dataset.old; delete t.dataset.ph; delete t.dataset.typed;
  if (t.value.trim() !== '') return;
  if (!typed) t.value = old;                                          // stuknięcie i wyjście: nic się nie zmienia
  else t.dispatchEvent(new Event('input', {bubbles:true}));           // skasowane: zapisz puste (Backspace w pustym polu nie wysłał input)
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && topSheet()) closeSheet();
  if (e.key === 'Enter' && e.target && e.target.id === 'newfolder'){ e.preventDefault(); ACT.folderCreate(); }
  if (e.key === 'Enter' && e.target && (e.target.id === 'pin0' || e.target.id === 'pin1' || e.target.id === 'pin2')){ e.preventDefault(); const nx = {pin0:'#pin1', pin1:'#pin2'}[e.target.id]; if (nx && $(nx)) $(nx).focus(); else ACT.pinGo(); }
  if (e.key === 'Enter' && e.target && e.target.id === 'rnfolder'){ e.preventDefault(); ACT.folderRename(); }
  if (e.key === 'Enter' && e.target && e.target.id === 'scan-ean'){ e.preventDefault(); ACT.scanGo(); }
  if (e.key === 'Enter' && e.target && e.target.id === 'shcode'){ e.preventDefault(); ACT.shareFind(); }
});

