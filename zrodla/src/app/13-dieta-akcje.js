/* ---------- akcje ---------- */
function openDietQty(o){
  const s = {type:'dietQty', meal:'sn', pid:null, entry:null, entryId:null, g:null, q:null, mode:'g', day:dietKey(), ...o}, b = qtyBase(s);
  if (s.entry){ s.g = s.entry.g; if (s.entry.q && b.pg){ s.mode = 'q'; s.q = s.entry.q; } }
  else {
    const lq = s.pid ? lastQty(s.pid) : null;
    if (lq && lq.q && b && b.pg && Math.abs((lq.pg || 0) - b.pg) < 0.05){ s.mode = 'q'; s.q = lq.q; s.g = r1(lq.q * b.pg); }   // porcja produktu bez zmian: te same sztuki
    else if (lq && lq.g > 0){ s.g = lq.g; }
    else if (b && b.pg){ s.mode = 'q'; s.q = 1; s.g = r1(b.pg); }
    else s.g = 100;
    if (lq) s.last = {g:s.g, mode:s.mode};
  }
  openSheet(s);
  const p0 = s.pid && prodOf(s.pid);
  if (p0 && p0.ean) fixLoad(p0.ean).then(fixPaint);   // karta „Wspólna baza” dorysowuje się po odczycie, nie blokuje dodawania
}
const sDay = s => (s && s.day) || dietKey();   // dzień, na którym otwarto arkusz
Object.assign(ACT, {
  dietDay(el){ const k = shiftKey(dietKey(), +el.dataset.d); if (k > dietMaxKey() || k < dietMinKey()) return; ui.dietDay = k === dietToday() ? null : k; render(); },
  dietToday(){ if (ui.dietDay){ ui.dietDay = null; render(); } },
  dietWk(){ LS.set(DWK_KEY, !(LS.get(DWK_KEY, false) === true)); render(); },
  dietWkDay(el){ const k = el.dataset.d; if (!k || k > dietMaxKey() || k < dietMinKey()) return; ui.dietDay = k === dietToday() ? null : k; render(); },
  dietAdd(el){ openSheet({type:'dietAdd', meal:el.dataset.meal, q:'', day:dietKey()}); focusSearch(); },   // fokus od razu, także na dotyku (E5-07)
  dietDone(){ clearSheets(); renderSheet(); render(); },
  dietAsk(el){   // „Dziś trening?”: tak = ręcznie ustawiony dzień treningowy; nie = tylko chowamy pytanie, trening zapisany później i tak się liczy
    const t = dietToday();
    if (el.dataset.v === '1'){ if (!dietCanEdit()) return; dayW(t).tr = true; persistDay(t, [], [], true); toast('Dziś dzień treningowy.'); }
    else LS.set(askKey(), t);
    render();
  },
  dietPrev(el){   // pusty posiłek: skopiuj ten sam posiłek z poprzedniego dnia (E4-14)
    if (!dietCanEdit()) return;
    const key = dietKey(), m = el.dataset.meal, src = (dayOf(shiftKey(key, -1)).meals[m] || []).slice().sort((a, b) => a.o - b.o);
    if (!src.length || (dayOf(key).meals[m] || []).length) return;
    const st = stampGoal(key), base = Date.now(), copies = src.map((e, i) => ({...clone(e), id:uid(), o:base + i})), ids = copies.map(c => c.id);
    (dayW(key).meals[m] ||= []).push(...copies); persistDay(key, ids, [], undefined, st); render();
    toastUndo('Skopiowano ' + cntTxt(ids.length), () => {
      const d = dayW(key); d.meals[m] = (d.meals[m] || []).filter(x => !ids.includes(x.id)); persistDay(key, [], ids); render();
    });
  },
  dietScan(el){ openSheet({type:'dietScan', meal:el.dataset.meal, day:sDay(topSheet()), ean:'', busy:false}); },
  scanGo(){ const i = $('#scan-ean'); scanLookup(i ? i.value : '', true); },
  dietPick(el){
    const s = topSheet(), p = prodOf(el.dataset.id); if (!p) return;
    openDietQty({meal:s.meal, pid:p.id, day:sDay(s), toTpl:!!s.toTpl});
  },
  dietQuick(el){ openSheet({type:'dietQuick', meal:el.dataset.meal, day:sDay(topSheet()), entryId:null, f:{n:'', k:'', b:'', w:'', t:''}}); },
  dietNewProd(el){ openSheet({type:'dietProd', id:null, meal:el.dataset.meal, toTpl:!!topSheet().toTpl, day:sDay(topSheet()), f:{n:topSheet().q || '', brand:'', u:'g', k:'', b:'', w:'', t:'', f:'', pg:'', po:'', pk:''}}); },
  dietEntDel(el){   // etap 4.4: usunięcie przesunięciem, z potwierdzeniem (na razie, wybór Kamila) i „Cofnij”
    if (!dietCanEdit()) return;
    const key = dietKey(), r = findEntry(key, el.dataset.id); if (!r) return;
    const ent = clone(r.e), m = r.m, sw = el.closest('.sw'); if (sw) swSet(sw, 0);   // wpis wraca na miejsce (także po „Anuluj”)
    confirmBox('Usunąć wpis?', `„${ent.n}” zniknie z posiłku „${mealName(m)}”.`, 'Usuń', () => {
    const cur = dayW(key).meals[m] || []; if (!cur.some(x => x.id === ent.id)) return;
    dayW(key).meals[m] = cur.filter(x => x.id !== ent.id);
    persistDay(key, [], [ent.id]); render();
    toastUndo('Usunięto', () => {
      const list = (dayW(key).meals[m] ||= []); if (list.some(x => x.id === ent.id)) return;
      list.push(ent); list.sort((a, b) => a.o - b.o); persistDay(key, [ent.id]); render();
    });
    });
  },
  dietEntry(el){
    const key = dietKey(), r = findEntry(key, el.dataset.id); if (!r) return;
    if (!r.e.pid || !(r.e.g > 0)){ const e = r.e; openSheet({type:'dietQuick', meal:r.m, day:key, entryId:e.id, f:{n:e.n === 'Szybki wpis' ? '' : e.n, k:fmtN(e.k), b:fmtN(e.b), w:fmtN(e.w), t:fmtN(e.t)}}); return; }
    openDietQty({meal:r.m, pid:r.e.pid, entry:clone(r.e), entryId:r.e.id, g:r.e.g, day:key});
  },
  dqChip(el){ const s = topSheet(); s.g = +el.dataset.v; const i = $('#dq-g'); if (i) i.value = fmtN(s.g); qtyOut(s); },
  dqPack(){   // całe opakowanie: ilość w g/ml (tryb sztuk przełączamy na g)
    const s = topSheet(), p = prodOf(s.pid); if (!p || !(p.pk > 0)) return;
    s.g = r1(p.pk); s.q = null; s.mode = 'g'; s.last = null; renderSheet();
  },
  dqPortion(){ const s = topSheet(); s.g = s.base.pg; const i = $('#dq-g'); if (i) i.value = fmtN(s.g); qtyOut(s); },
  dqMode(el){
    const s = topSheet(), pg = s.base.pg, m = el.dataset.m; if (!pg || m === s.mode) return;
    if (m === 'q'){ s.q = s.g > 0 ? Math.max(0.01, round2(s.g / pg)) : 1; s.g = r1(s.q * pg); }
    else s.g = s.q > 0 ? r1(s.q * pg) : pg;
    s.mode = m; renderSheet();
  },
  dqQ(el){   // − / +: o 1 sztukę, najmniej 0,5 (ułamek można też wpisać)
    const s = topSheet(), pg = s.base.pg, max = Math.floor(DLIM.qty / pg * 100) / 100, d = +el.dataset.d;
    const q = Math.min(max, Math.max(0.5, round2(s.q > 0 ? s.q + d : d > 0 ? 1 : 0.5)));
    s.q = q; s.g = r1(q * pg); const i = $('#dq-q'); if (i) i.value = fmtN(q); qtyOut(s);
  },
  dqMeal(el){ const s = topSheet(); s.meal = el.dataset.meal; $$('[data-act="dqMeal"]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.meal === s.meal))); },
  dqStar(){
    const s = topSheet(), p = prodOf(s.pid); if (!p || !dietCanEdit()) return;
    const m = ensureMine(p); m.star = !m.star; persistDiet({put:[m.id]}); renderSheet();
  },
  dqEditProd(){
    const s = topSheet(), p = prodOf(s.pid); if (!p) return;
    openSheet({type:'dietProd', id:p.id, scan:p.src === 'scan', off:!!p.off, fx:!!p.fx, fixEan:/^[0-9]{8,14}$/.test(p.ean || '') && !storeEan(p.ean) ? p.ean : '', rep:false, f:{n:p.n, brand:p.brand, u:p.u, k:fmtN(p.k), b:fmtN(p.b), w:fmtN(p.w), t:fmtN(p.t), f:fmtN(p.f), pg:p.pg ? fmtN(p.pg) : '', po:p.po, pk:p.pk ? fmtN(p.pk) : ''}});
  },
  dqSave(){
    const s = topSheet(), g = s.g, key = sDay(s), qm = s.mode === 'q' && !!s.base.pg;
    if (qm && !(s.q > 0)){ toast('Podaj liczbę sztuk.'); return; }
    if (!(g >= 1 && g <= DLIM.qty)){ toast(qm ? `Razem ma wyjść od 1 do 5000 ${s.base.u}.` : 'Podaj ilość od 1 do 5000.'); return; }
    const m = qtyMacro(s), pc = qm ? {q:round2(s.q), po:s.base.po || '1 porcja', pg:s.base.pg} : {};   // wpis w sztukach pamięta liczbę sztuk i opis porcji
    if (s.toTpl){   // składnik gotowego posiłku: do szkicu w arkuszu edycji, nie do dnia
      const ei = sheets.map(x => x.type).lastIndexOf('dietTplEdit'), p = s.entry ? null : prodOf(s.pid); if (ei < 0 || (!s.entry && !p)) return;
      let it;
      if (s.entry){ it = {...s.entry, g:r1(g), ...m}; for (const f of ['q', 'po', 'pg']) delete it[f]; Object.assign(it, pc); }
      else it = {pid:p.id, n:p.n, g:r1(g), ...m, p100:per100(s.base), ...pc, ...(p.u === 'ml' ? {u:'ml'} : {})};
      const E = sheets[ei]; if (s.entry) E.items[s.tplIdx] = tplItem(it); else E.items.push(tplItem(it));
      while (sheets.length > ei + 1) popSheet(); renderSheet(); return;
    }
    if (s.entry){
      const r = findEntry(key, s.entryId); if (!r){ toast('Tego wpisu już nie ma.'); clearSheets(); renderSheet(); render(); return; }
      Object.assign(r.e, {g:r1(g), ...m}); for (const f of ['q', 'po', 'pg']) delete r.e[f]; Object.assign(r.e, pc);
      if (r.m !== s.meal){ const from = dayW(key).meals[r.m]; from.splice(from.findIndex(x => x.id === r.e.id), 1); r.e.o = Date.now(); (dayW(key).meals[s.meal] ||= []).push(r.e); }
      persistDay(key, [r.e.id]); clearSheets(); renderSheet(); render(); toast('Zapisano zmiany.'); return;
    }
    const p = prodOf(s.pid); if (!p || !dietCanEdit()) return;
    const mine = ensureMine(p); mine.uses++; mine.last = Date.now(); persistDiet({put:[mine.id]});
    if (SHARED_NEW.has(mine.id) && !sharedHeld(mine)){ sharedPut(mine, SHARED_NEW.get(mine.id)); SHARED_NEW.delete(mine.id); }   // pierwszy raz: do wspólnej bazy
    const st = stampGoal(key), id = uid(); (dayW(key).meals[s.meal] ||= []).push({id, pid:p.id, n:p.n, g:r1(g), ...m, p100:per100(s.base), o:Date.now(), ...pc, ...(p.u === 'ml' ? {u:'ml'} : {})});
    persistDay(key, [id], [], undefined, st); backToAdd(s.meal, key, p.n, s.viaScan);
  },
  dqDelete(){
    const s = topSheet(), key = sDay(s), r = findEntry(key, s.entryId); if (!r) return;
    dayW(key).meals[r.m] = dayW(key).meals[r.m].filter(x => x.id !== r.e.id);
    persistDay(key, [], [r.e.id]); clearSheets(); renderSheet(); render(); toast('Usunięto wpis.');
  },
  dkSave(){
    const s = topSheet(), f = s.f, key = sDay(s);
    const v = {k:num(f.k), b:num(f.b), w:num(f.w), t:num(f.t)};
    const bad = (x, hi) => x != null && (x < 0 || x > hi);
    let err = '';
    if (bad(v.k, DLIM.gk) || [v.b, v.w, v.t].some(x => bad(x, DLIM.gmac))) err = `Kalorie: 0–${DLIM.gk}, makro: 0–${DLIM.gmac} g.`;
    else if (v.k == null && v.b == null && v.w == null && v.t == null) err = 'Podaj kalorie albo makro.';
    if (err){ s.err = err; renderSheet(); return; }
    const e0 = {b:v.b || 0, w:v.w || 0, t:v.t || 0}, k = v.k != null ? v.k : 4 * e0.b + 4 * e0.w + 9 * e0.t;
    const ent = {pid:null, n:f.n.trim() || 'Szybki wpis', g:null, k:r1(k), b:r1(e0.b), w:r1(e0.w), t:r1(e0.t)};
    let id = s.entryId, st;
    if (id){
      const r = findEntry(key, id); if (!r){ toast('Tego wpisu już nie ma.'); clearSheets(); renderSheet(); render(); return; }
      Object.assign(r.e, ent);
    } else { st = stampGoal(key); id = uid(); (dayW(key).meals[s.meal] ||= []).push({id, ...ent, o:Date.now()}); }
    persistDay(key, [id], [], undefined, st);
    if (s.entryId){ clearSheets(); renderSheet(); render(); toast('Zapisano zmiany.'); }
    else backToAdd(s.meal, key, ent.n);
  },
  dkDelete(){
    const s = topSheet(), key = sDay(s), r = findEntry(key, s.entryId); if (!r) return;
    dayW(key).meals[r.m] = dayW(key).meals[r.m].filter(x => x.id !== r.e.id);
    persistDay(key, [], [r.e.id]); clearSheets(); renderSheet(); render(); toast('Usunięto wpis.');
  },
  offUse(){   // wartości z Open Food Facts zamiast niepotwierdzonych ze wspólnej bazy (tylko u siebie; bazy to nie zmienia)
    const s = topSheet(), a = s && OFF_ALT.get(s.pid), c = s && SCAN_CACHE.get(s.pid); if (!a || !c) return;
    const n = cleanProd({...c, ...a, off:true, fx:false}); if (!n) return;
    SCAN_CACHE.set(s.pid, n); OFF_PICKED.add(s.pid); OFF_ALT.delete(s.pid); renderSheet(); toast('Użyto wartości z Open Food Facts.');
  },
  fixUse(){
    const s = topSheet(), p = prodOf(s.pid), c = p && FIXC.get(p.ean), m = p && DIET.mine.find(x => x.id === p.id);
    if (!m || !c || !c.shared || !dietCanEdit()) return;
    const sh = c.shared, d = fixDiff(m, sh);
    if (d.some(x => x.kind === 'w')){ Object.assign(m, {u:sh.u === 'ml' ? 'ml' : 'g', k:r1(sh.k), b:r1(sh.b), w:r1(sh.w), t:r1(sh.t), f:r1(sh.f || 0)}); delete m.off; }   // porcja zostaje moja
    if (d.some(x => x.kind === 'n')) Object.assign(m, {n:String(sh.n), brand:String(sh.brand || '')});
    if (sh.fw || sh.fn) m.fx = true; else delete m.fx;   // dawny ślad awansu głosami
    persistDiet({put:[m.id]}); renderSheet(); toast('Użyto wartości ze wspólnej bazy.');
  },
  fixMine(){
    const s = topSheet(), p = prodOf(s.pid), c = p && FIXC.get(p.ean); if (!p || !c || !c.shared || !inMine(p.id)) return;
    const kinds = fixTodo(p, c);
    if (kinds.length) fixReport(p.ean, p, kinds);
  },
  fixWithdraw(el){
    const s = topSheet(), p = prodOf(s.pid), kind = el.dataset.kind; if (!p || !FOLDER || !FIX_KINDS.includes(kind)) return;
    withTimeout(FB.deleteDoc(FB.doc(FB.db, 'reports', repId(p.ean, kind, FOLDER.id))))
      .then(() => { toast('Zgłoszenie wycofane.'); return fixLoad(p.ean, true); }, () => toastErr('Nie udało się wycofać zgłoszenia. Spróbuj później.'))
      .then(() => fixPaint());
  },
  repOpen(){ if (!isOwnerAcc()) return; REP.items = []; openSheet({type:'reports'}); repLoad(); },
  repReload(){ repLoad(); },
  repOk(el){
    const id = el.dataset.id; el.disabled = true;
    repApprove(id).then(ok => {
      if (ok){ REP.items = REP.items.filter(i => i.id !== id); toast('Wspólna baza poprawiona.'); renderSheet(); }
      else { toastErr('Nie udało się zatwierdzić. Lista zostanie odświeżona.'); repLoad(); }
    });
  },
  repNo(el){
    const id = el.dataset.id, x = REP.items.find(i => i.id === id); if (!x) return;
    confirmBox('Odrzucić zgłoszenie?', 'Zgłoszenie zniknie, a wspólna baza zostanie bez zmian.', 'Odrzuć', () => {
      withTimeout(sharedUser()).then(() => withTimeout(FB.deleteDoc(FB.doc(FB.db, 'reports', id))))
        .then(() => { REP.items = REP.items.filter(i => i.id !== id); toast('Zgłoszenie odrzucone.'); renderSheet(); },
          () => { toastErr('Nie udało się odrzucić. Spróbuj ponownie.'); repLoad(); });
    });
  },
  dpUnit(el){ const s = topSheet(); s.f.u = el.dataset.u; $$('[data-act="dpUnit"]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.u === s.f.u))); },
  dpSave(){
    const s = topSheet(), f = s.f; if (!dietCanEdit()) return;
    const v = {n:f.n.trim(), k:num(f.k), b:num(f.b), w:num(f.w), t:num(f.t), f:num(f.f), pg:num(f.pg), pk:num(f.pk)};
    let err = '';
    if (!v.n) err = 'Podaj nazwę produktu.';
    else if (v.k == null) err = 'Podaj kalorie na 100 ' + f.u + '.';
    else if (v.k < 0 || v.k > DLIM.k) err = `Kalorie na 100 ${f.u}: od 0 do ${DLIM.k}.`;
    else if ([v.b, v.w, v.t, v.f].some(x => x != null && (x < 0 || x > DLIM.mac))) err = `Białko, węgle, tłuszcz i błonnik: od 0 do ${DLIM.mac} g na 100 ${f.u}.`;
    else if ((v.b || 0) + (v.w || 0) + (v.t || 0) + (v.f || 0) > DLIM.sum) err = `Suma białka, węgli, tłuszczu i błonnika nie może przekraczać ${DLIM.sum} g na 100 ${f.u}.`;
    else if (v.pg != null && (v.pg <= 0 || v.pg > DLIM.qty)) err = 'Porcja: od 1 do 5000.';
    else if (v.pk != null && (v.pk <= 0 || v.pk > DLIM.qty)) err = 'Waga opakowania: od 1 do 5000.';
    if (err){ s.err = err; renderSheet(); return; }
    const base = s.id ? (DIET.mine.find(x => x.id === s.id) || prodOf(s.id)) : null;
    const rec = cleanProd({...(base || {}), id:s.id || s.ean || 'o-' + uid(), n:v.n, brand:f.brand, u:f.u, k:v.k, b:v.b || 0, w:v.w || 0, t:v.t || 0, f:v.f || 0, pg:v.pg || null, po:f.po, pk:v.pk || null,
      src:base ? base.src : (s.ean ? 'scan' : 'own'), ean:base ? base.ean : (s.ean || ''), off:base ? base.off : !!s.off, star:base ? base.star : false, uses:base ? base.uses : 0, last:base ? base.last : 0});
    if (!s.id && s.ean) SHARED_NEW.set(rec.id, 'user');
    else if (!(s.id && sharedHeld(base))) SHARED_NEW.delete(rec.id);   // poprawka cudzych danych jest osobista – nie trafia do wspólnej bazy
    else if (inMine(rec.id)){ sharedPut(rec, 'user'); SHARED_NEW.delete(rec.id); }   // wstrzymany produkt, już dodany do posiłku: wartości potwierdzone formularzem
    else SHARED_NEW.set(rec.id, 'user');   // potwierdzony przed pierwszym dodaniem: trafi do bazy przy „Dodaj”
    const i = DIET.mine.findIndex(x => x.id === rec.id);
    if (i >= 0) DIET.mine[i] = rec; else DIET.mine.push(rec);
    persistDiet({put:[rec.id]});
    if (s.fixEan && s.rep === true && sharedOn() && rec.ean === s.fixEan) fixAuto(rec);   // osobista poprawka + (po zaznaczeniu) zgłoszenie do sprawdzenia przez właściciela
    if ((s.meal || s.toTpl) && !s.id){ popSheet(); openDietQty({meal:s.meal, pid:rec.id, day:sDay(s), toTpl:!!s.toTpl, viaScan:!!s.viaScan}); toast('Zapisano produkt.'); }
    else { popSheet(); renderSheet(); render(); toast('Zapisano produkt.'); }
  },
  dpDelete(){
    const s = topSheet(), id = s.id, p = DIET.mine.find(x => x.id === id); if (!p || !dietCanEdit()) return;
    confirmBox('Usunąć z moich produktów?', `„${p.n}” zniknie z listy. Wpisy w dziennikach zostają.`, 'Usuń', () => {
      DIET.mine = DIET.mine.filter(x => x.id !== id); persistDiet({del:[id]}); clearSheets(); renderSheet(); render(); toast('Usunięto produkt.');
    });
  },
  dietMeals(){ if (dietCanEdit()) openSheet({type:'dietMeals'}); },
  dmAdd(){
    const s = topSheet(), el = $('#dm-new'), n = (el ? el.value : '').trim().slice(0, MEAL_NAME_MAX);
    if (!n){ s.err = 'Wpisz nazwę posiłku.'; renderSheet(); return; }
    if (DIET.meals.length >= MEAL_MAX) return;
    let id; do id = 'm' + Math.random().toString(36).slice(2, 8); while (DIET.meals.some(m => m.id === id));
    DIET.meals.push({id, n}); syncMeals(); s.err = ''; persistDiet({meals:true}); renderSheet(); render();
  },
  dmMove(el){
    const i = DIET.meals.findIndex(m => m.id === el.dataset.id), j = i + +el.dataset.d; if (i < 0 || j < 0 || j >= DIET.meals.length) return;
    [DIET.meals[i], DIET.meals[j]] = [DIET.meals[j], DIET.meals[i]]; syncMeals(); persistDiet({meals:true}); renderSheet(); render();
  },
  dmDel(el){
    const m = DIET.meals.find(x => x.id === el.dataset.id); if (!m || DIET.meals.length <= 1) return;
    confirmBox(`Usunąć posiłek „${m.n}”?`, 'Wpisy zapisane w tym posiłku nie zostaną skasowane – w dniach, w których są, pojawią się w sekcji „Inny posiłek”.', 'Usuń posiłek', () => {
      DIET.meals = DIET.meals.filter(x => x.id !== m.id); syncMeals(); persistDiet({meals:true}); render();
    });
  },
  waAdd(el){
    if (!dietCanEdit()) return;
    const key = dietKey(); setWater(key, (dayOf(key).wa || 0) + +el.dataset.v, true); render();
  },
  waCustom(){ if (dietCanEdit()) openSheet({type:'dietWater', add:true, v:'', day:dietKey(), err:''}); },
  dietWaterEdit(){ if (dietCanEdit()) openSheet({type:'dietWater', v:String(dayOf(dietKey()).wa || ''), day:dietKey(), err:''}); },
  dwSave(){
    const s = topSheet(), el = $('#dw-v'), v = num(el ? el.value : s.v);
    if (v != null && (v < 0 || v > WATER_MAX)){ s.v = el.value; s.err = `Od 0 do ${WATER_MAX} ml.`; renderSheet(); return; }
    if (s.add){ if (!(v > 0)){ s.v = el ? el.value : ''; s.err = 'Wpisz ilość większą od 0.'; renderSheet(); return; } setWater(s.day, (dayOf(s.day).wa || 0) + v, true); }
    else setWater(s.day, v || 0); clearSheets(); renderSheet(); render();
  },
  supTake(el){
    if (!dietCanEdit()) return;
    const key = dietKey(), id = el.dataset.id, d = dayW(key), taken = !!(d.sp && d.sp[id]);
    if (taken){ delete d.sp[id]; if (!Object.keys(d.sp).length) delete d.sp; } else (d.sp ||= {})[id] = true;
    persistDay(key, [], [], undefined, {sp:{[id]:taken ? null : true}}); render();
  },
  dietSup(){ if (dietCanEdit()) openSheet({type:'dietSup', err:''}); },
  supAdd(){
    const s = topSheet(), el = $('#sup-new'), n = (el ? el.value : '').trim().slice(0, SUP_N), d = (($('#sup-newd') || {}).value || '').trim().slice(0, SUP_D);
    if (!n){ s.err = 'Wpisz nazwę suplementu.'; renderSheet(); return; }
    if (Object.keys(DIET.sup).length >= SUP_MAX) return;
    const id = 's-' + uid(); DIET.sup[id] = {id, n, d, o:Date.now()};
    s.err = ''; persistDiet({supPut:[id]}); renderSheet(); render();
  },
  supMove(el){
    const L = supList(), i = L.findIndex(x => x.id === el.dataset.id), j = i + +el.dataset.d; if (i < 0 || j < 0 || j >= L.length) return;
    const a = L[i], b = L[j], oa = a.o; a.o = b.o; b.o = oa;
    if (a.o === b.o) { L.forEach((x, k) => { x.o = k; }); [L[i].o, L[j].o] = [j, i]; }
    persistDiet({supPut:L.map(x => x.id)}); renderSheet(); render();
  },
  supDel(el){
    const x = DIET.sup[el.dataset.id]; if (!x) return;
    confirmBox(`Usunąć suplement „${x.n}”?`, 'Odhaczenia w minionych dniach zostają na koncie, ale nie będą widoczne.', 'Usuń', () => {
      delete DIET.sup[x.id]; persistDiet({supDel:[x.id]}); renderSheet(); render();
    });
  },
  dietGoals(){
    const G = DIET.goals, T = DIET.goalsT, fm = o => ({k:o.k ? fmtN(o.k) : '', b:o.b ? fmtN(o.b) : '', w:o.w ? fmtN(o.w) : '', t:o.t ? fmtN(o.t) : ''});
    openSheet({type:'dietGoals', tab:'n', f:fm(G), fT:fm(T), wg:DIET.wg ? String(DIET.wg) : ''}); goalsHint();
  },
  dgTab(el){ const s = topSheet(); if (!s || s.type !== 'dietGoals' || s.tab === el.dataset.v) return; s.tab = el.dataset.v; s.err = ''; renderSheet(); goalsHint(); },
  dgCopy(){ const s = topSheet(); if (!s || s.type !== 'dietGoals') return; s.fT = {...s.f}; s.err = ''; renderSheet(); goalsHint(); },
  dietTr(){
    const k = dietKey(), cur = DAYS[k] && typeof DAYS[k].tr === 'boolean' ? DAYS[k].tr : null, next = cur === null ? true : cur ? false : null;
    if (next === null) delete DAYS[k].tr; else dayW(k).tr = next;
    persistDay(k, [], [], next); render();
    const T = goalSetOf(k).gt, none = !(T.k || T.b || T.w || T.t), tr = isTrainDay(k);
    toast((next === null ? `Automatycznie: ${tr ? 'dzień treningowy (jest zapisany trening)' : 'dzień odpoczynku (brak zapisanego treningu)'}.` : `Ustawiono ręcznie: ${tr ? 'dzień treningowy' : 'dzień odpoczynku'}.`) + (none ? ' Cele treningowe nie są ustawione – cele bez zmian.' : ''));
  },
  dgSave(){
    const s = topSheet(); if (!dietCanEdit()) return;
    const rd = f => ({k:num(f.k), b:num(f.b), w:num(f.w), t:num(f.t)}), vn = rd(s.f), vt = rd(s.fT);
    for (const [tab, v] of [['n', vn], ['t', vt]]){   // błąd pokazujemy w zakładce, której dotyczy
      const pre = tab === 't' ? 'Dzień treningowy – ' : '';
      if (v.k != null && (v.k < 0 || v.k > DLIM.gk)){ s.tab = tab; s.err = `${pre}Kalorie: od 0 do ${DLIM.gk}.`; renderSheet(); goalsHint(); return; }
      if ([v.b, v.w, v.t].some(x => x != null && (x < 0 || x > DLIM.gmac))){ s.tab = tab; s.err = `${pre}Makro: od 0 do ${DLIM.gmac} g.`; renderSheet(); goalsHint(); return; }
    }
    const wgv = num(s.wg);
    if (wgv != null && (wgv < 0 || wgv > WATER_MAX)){ s.tab = 'n'; s.err = `Woda: od 0 do ${WATER_MAX} ml.`; renderSheet(); goalsHint(); return; }
    const nwg = wgv != null && wgv > 0 ? Math.round(wgv) : null, wgCh = nwg !== DIET.wg; DIET.wg = nwg;
    const g = x => x != null && x > 0 ? r1(x) : null, mk = v => ({k:g(v.k), b:g(v.b), w:g(v.w), t:g(v.t)});
    DIET.goals = mk(vn); const nt = mk(vt), tCh = JSON.stringify(nt) !== JSON.stringify(DIET.goalsT); DIET.goalsT = nt;
    persistDiet({goals:true, goalsT:tCh, wg:wgCh}); restampGoals(); clearSheets(); renderSheet(); render(); toast('Zapisano cele.');
  },
});
Object.assign(BIND, {
  dmName(t){ const m = DIET.meals.find(x => x.id === t.dataset.id), n = t.value.trim().slice(0, MEAL_NAME_MAX); if (!m || !n || m.n === n) return; m.n = n; syncMeals(); persistDiet({meals:true}); render(); },
  dietq(t){ const s = topSheet(); s.q = t.value; if (s.tab !== 'g') sharedSearch(); fillDietList(); },
  scanean(t){ const d = t.value.replace(/\D/g, ''); if (d !== t.value) t.value = d; topSheet().ean = d; },
  dqq(t){
    const s = topSheet(), pg = s.base.pg, max = Math.floor(DLIM.qty / pg * 100) / 100; let v = num(t.value);
    if (v != null && v > max){ v = max; t.value = fmtN(v); toast(`Maksymalnie ${fmtN(max)} szt.`); }
    s.q = v != null && v > 0 ? v : null; s.g = s.q ? r1(s.q * pg) : null; qtyOut(s);
  },
  dqg(t){
    const s = topSheet(); let v = num(t.value);
    if (v != null && v > DLIM.qty){ v = DLIM.qty; t.value = fmtN(v); toast('Maksymalnie 5000.'); }
    s.g = v != null && v > 0 ? v : null; qtyOut(s);
  },
  df(t){ topSheet().f[t.dataset.f] = t.value; },
  dp(t){ const s = topSheet(); s.f[t.dataset.f] = t.value; prodWarn(); },
  dpRep(t){ topSheet().rep = t.checked; },
  dgw(t){ topSheet().wg = t.value; },
  supName(t){ const x = DIET.sup[t.dataset.id], n = t.value.trim().slice(0, SUP_N); if (!x || !n || x.n === n) return; if (!dietCanEdit()) return; x.n = n; persistDiet({supPut:[x.id]}); render(); },
  supDose(t){ const x = DIET.sup[t.dataset.id], d = t.value.trim().slice(0, SUP_D); if (!x || x.d === d) return; if (!dietCanEdit()) return; x.d = d; persistDiet({supPut:[x.id]}); render(); },
  dg(t){ const s = topSheet(); (s.tab === 't' ? s.fT : s.f)[t.dataset.f] = t.value; goalsHint(); },
});

/* ---------- kalkulator zapotrzebowania (etap 3.2): arkusz otwierany z „Dziennych celów” ---------- */
const PAL_TXT = {1.2:['1,2', 'Praca siedząca, bez treningów'], 1.375:['1,375', '1–3 treningi w tygodniu'], 1.55:['1,55', '3–5 treningów w tygodniu'], 1.725:['1,725', '6–7 treningów lub praca fizyczna'], 1.9:['1,9', 'Bardzo ciężka praca + treningi']};
const CALC_GOALS = {red:'Redukcja', utr:'Utrzymanie', masa:'Masa'};
const r5 = v => Math.round(v / 5) * 5, r10 = v => Math.round(v / 10) * 10;
const WT_FRESH_DAYS = 14;   // starszego pomiaru kalkulator nie bierze, tylko pyta o aktualną masę (E4-11)
const wtOld = k => k < shiftKey(dietToday(), -WT_FRESH_DAYS);
function calcWeight(){   // skąd bierzemy masę: średnia 7 dni z dziś, inaczej ostatni pomiar nie starszy niż 14 dni, inaczej pole w arkuszu
  const a = wtAvg7(dietToday()); if (a != null) return {kg:a, txt:`z średniej 7 dni: ${fmtKg(a)} kg`};
  const k = wtDays().pop(); if (k && !wtOld(k)) return {kg:DIET.wt[k], txt:`z ostatniego pomiaru (${fmtDate(keyToDate(k), {day:'numeric', month:'short'})}): ${fmtKg(DIET.wt[k])} kg`};
  return null;
}
// podpis pod polem masy: przy starym pomiarze jego data i wartość
function calcKgNote(){
  const k = wtDays().pop();
  if (!k || !wtOld(k)) return 'Zapiszę ją jako pomiar na dziś.';
  return `Ostatni pomiar: ${fmtDate(keyToDate(k), {day:'numeric', month:'long', year:'numeric'})} (${fmtKg(DIET.wt[k])} kg) – starszy niż ${WT_FRESH_DAYS} dni, więc wpisz aktualną masę. Po „Ustaw jako cele” zapiszę ją jako pomiar na dziś.`;
}
// Mifflin-St Jeor (1990); białko Morton i in. 2018, Helms i in. 2014; tłuszcz 25% kcal, min 0,6 g/kg; węgle = reszta
function calcNeeds(p, kg){
  const age = new Date().getFullYear() - p.by, h = p.h;
  const bmr = 10 * kg + 6.25 * h - 5 * age + (p.sex === 'm' ? 5 : -161), tdee = bmr * p.pal;
  let kcal = r10(tdee * (p.goal === 'red' ? 0.8 : p.goal === 'masa' ? 1.1 : 1)); const floor = Math.ceil(bmr / 10) * 10, floored = kcal < floor; if (floored) kcal = floor;
  const bmi = kg / ((h / 100) ** 2), ref = 25 * (h / 100) ** 2, high = bmi >= 30, pk = high ? ref : kg;
  const b = r5(pk * (p.goal === 'red' ? 2.2 : 1.8)), t = r5(Math.max(kcal * 0.25 / 9, 0.6 * kg)), w = Math.max(0, r5((kcal - 4 * b - 9 * t) / 4));
  return {bmr, tdee, kcal, b, w, t, floored, high, ref};
}
function calcRead(s){   // → {p, kg} gdy wszystko poprawne, inaczej {err}
  const f = s.f, yr = new Date().getFullYear(), by = num(f.by), h = num(f.h), kg = s.wt ? s.wt.kg : num(f.kg);
  if (by != null && (!Number.isInteger(by) || yr - by < 14 || yr - by > 100)) return {err:'Rok urodzenia: wiek od 14 do 100 lat.'};
  if (h != null && (h < 120 || h > 230)) return {err:'Wzrost: od 120 do 230 cm.'};
  if (!s.wt && kg != null && (kg < WT_MIN || kg > WT_MAX)) return {err:`Masa: od ${WT_MIN} do ${WT_MAX} kg.`};
  if (!f.sex || by == null || h == null || kg == null || !f.pal || !f.goal) return {err:'Uzupełnij wszystkie pola, żeby zobaczyć wynik.', incomplete:true};
  return {p:{sex:f.sex, by, h:Math.round(h), pal:+f.pal, goal:f.goal}, kg};
}
SHEETS.dietCalc = s => {
  const f = s.f, chip = (k, v, lbl) => `<button class="chip" data-act="dcSet" data-k="${k}" data-v="${v}" aria-pressed="${String(f[k]) === String(v)}">${lbl}</button>`;
  return sheetHead('Kalkulator zapotrzebowania') + `
    <div class="field"><span class="lbl">Płeć</span><div class="chips" role="group" aria-label="Płeć">${chip('sex', 'm', 'Mężczyzna')}${chip('sex', 'k', 'Kobieta')}</div></div>
    <div class="row" style="flex-wrap:nowrap;align-items:flex-start"><div class="field" style="flex:1;min-width:0"><label class="lbl" for="dc-by">Rok urodzenia</label><input class="input" id="dc-by" inputmode="numeric" data-bind="dc" data-f="by" value="${esc(f.by)}" placeholder="np. 1998" autocomplete="off"></div>
    <div class="field" style="flex:1;min-width:0"><label class="lbl" for="dc-h">Wzrost (cm)</label><input class="input" id="dc-h" inputmode="numeric" data-bind="dc" data-f="h" value="${esc(f.h)}" placeholder="np. 180" autocomplete="off"></div></div>
    ${s.wt ? `<p class="note">Masa ciała ${esc(s.wt.txt)}.</p>` : `<div class="field"><label class="lbl" for="dc-kg">Masa ciała (kg)</label><input class="input" id="dc-kg" inputmode="decimal" data-bind="dc" data-f="kg" value="${esc(f.kg)}" placeholder="np. 75,4" autocomplete="off" aria-describedby="dc-kg-n"><span class="note" id="dc-kg-n">${esc(calcKgNote())}</span></div>`}
    <div class="field"><span class="lbl">Aktywność</span><div class="dc-pal" role="group" aria-label="Aktywność">${PALS.map(v => `<button data-act="dcSet" data-k="pal" data-v="${v}" aria-pressed="${+f.pal === v}">${PAL_TXT[v][0]} <small>${PAL_TXT[v][1]}</small></button>`).join('')}</div></div>
    <div class="field"><span class="lbl">Cel</span><div class="chips" role="group" aria-label="Cel">${PROF_GOALS.map(g => chip('goal', g, CALC_GOALS[g])).join('')}</div></div>
    <div class="dc-out" id="dc-out" aria-live="polite"></div>
    <div class="sheet-f dc-f"><p class="dc-sum num" id="dc-sum" role="status"></p><button class="btn" data-act="closeSheet">Anuluj</button><button class="btn primary" data-act="dcApply" id="dc-apply" disabled>Ustaw jako cele</button></div>`;
};
function calcOut(){
  const s = topSheet(), el = $('#dc-out'); if (!s || s.type !== 'dietCalc' || !el) return;
  const r = calcRead(s), btn = $('#dc-apply'), sum = $('#dc-sum'); if (btn) btn.disabled = !r.p;
  if (!r.p){ el.innerHTML = ''; if (sum){ sum.textContent = r.err; sum.style.color = r.incomplete ? 'var(--muted)' : 'var(--bad)'; } return; }
  const n = calcNeeds(r.p, r.kg), tile = (l, v, u) => `<div class="tile"><div class="l">${l}</div><div class="v">${v}${u ? ` <small>${u}</small>` : ''}</div></div>`;
  const pc = (g, c) => Math.round(g * c / n.kcal * 100), mac = (l, g, c) => tile(l, fmtN(g), `g · ${pc(g, c)}%`);
  if (sum){ sum.style.color = ''; sum.innerHTML = `Cel: <b>${fmtN(n.kcal)} kcal</b> · B ${fmtN(n.b)} · W ${fmtN(n.w)} · T ${fmtN(n.t)} g`; }
  el.innerHTML = `<div class="tiles">${tile('Podstawowa przemiana (BMR)', fmtN(Math.round(n.bmr)), 'kcal')}${tile('Zapotrzebowanie (TDEE)', fmtN(Math.round(n.tdee)), 'kcal')}</div>
    <div class="tiles" style="grid-template-columns:minmax(0,1fr)">${tile(`Cel: ${CALC_GOALS[r.p.goal].toLowerCase()}`, fmtN(n.kcal), 'kcal dziennie')}</div>
    <div class="dc-mac">${mac('Białko', n.b, 4)}${mac('Węgle', n.w, 4)}${mac('Tłuszcz', n.t, 9)}</div>
    ${n.floored ? '<p class="note">Nie schodź poniżej podstawowej przemiany materii – cel ustawiony na jej poziomie.</p>' : ''}
    ${n.high ? `<p class="note">BMI ≥ 30: białko liczone od masy dla BMI 25 (${fmtN(r1(n.ref))} kg).</p>` : ''}
    ${n.w < 50 ? `<p class="note" style="color:var(--bad);font-weight:600">Mało węglowodanów (${fmtN(n.w)} g). Rozważ wyższy cel kalorii.</p>` : ''}
    <p class="note">To punkt startu – po 2–3 tygodniach skoryguj o trend wagi.</p>
    <p class="dc-src">Źródła: Mifflin i in. 1990 (BMR); Morton i in. 2018, Helms i in. 2014, ISSN 2017 (białko); tłuszcz 25% kcal, min. 0,6 g/kg.</p>`;
}
function calcSaveProf(){
  const s = topSheet(); if (!s || s.type !== 'dietCalc') return;
  const f = s.f, p = cleanProf({sex:f.sex, by:num(f.by), h:num(f.h), pal:f.pal, goal:f.goal});
  if (p && JSON.stringify(p) !== JSON.stringify(DIET.prof)){ DIET.prof = p; persistDiet({prof:true}); }
}
Object.assign(ACT, {
  dietCalc(){
    if (!dietCanEdit()) return;
    const p = DIET.prof || {}, w = calcWeight();
    openSheet({type:'dietCalc', wt:w, f:{sex:p.sex || '', by:p.by != null ? String(p.by) : '', h:p.h != null ? String(p.h) : '', pal:p.pal != null ? String(p.pal) : '', goal:p.goal || '', kg:''}});
  },
  dcSet(el){
    const s = topSheet(); if (!s) return; s.f[el.dataset.k] = el.dataset.v;
    $$(`[data-act="dcSet"][data-k="${el.dataset.k}"]`, $('#sheet')).forEach(b => b.setAttribute('aria-pressed', b.dataset.v === el.dataset.v));
    calcOut();
  },
  dcApply(){
    const s = topSheet(); if (!s || s.type !== 'dietCalc' || !dietCanEdit()) return;
    const r = calcRead(s); if (!r.p) return;
    const n = calcNeeds(r.p, r.kg), today = dietToday(), wp = [], below = sheets[sheets.length - 2], isT = !!(below && below.type === 'dietGoals' && below.tab === 't');   // kalkulator wypełnia tylko aktywną zakładkę
    if (!s.wt){ DIET.wt[today] = r1(r.kg); wp.push(today); }   // masa wpisana w arkuszu = pomiar na dziś
    if (isT) DIET.goalsT = {k:n.kcal, b:n.b, w:n.w, t:n.t}; else DIET.goals = {k:n.kcal, b:n.b, w:n.w, t:n.t};
    DIET.prof = cleanProf(r.p);
    persistDiet({goals:!isT, wtPut:wp, prof:true, goalsT:isT}); restampGoals();
    popSheet(); const under = topSheet();
    if (under && under.type === 'dietGoals') Object.assign(isT ? under.fT : under.f, {k:fmtN(n.kcal), b:fmtN(n.b), w:fmtN(n.w), t:fmtN(n.t)});
    renderSheet(); render(); toast('Cele ustawione z kalkulatora.');
  },
});
Object.assign(BIND, { dc(t){ const s = topSheet(); if (!s) return; s.f[t.dataset.f] = t.value; calcOut(); } });

/* ---------- masa ciała: arkusze i akcje (karta i wykres przy wykresach historii) ---------- */
SHEETS.wtAdd = s => {
  const today = dietToday(), d = s.f.d, has = DIET.wt[d] != null, days = wtDays(), last = days.length ? DIET.wt[days[days.length - 1]] : null;
  return sheetHead(has && s.edit ? 'Edytuj pomiar' : 'Dodaj pomiar') + `
    <div class="row" style="flex-wrap:nowrap;align-items:flex-start"><div class="field" style="flex:1.3;min-width:0"><label class="lbl" for="wt-d">Data</label><input class="input" id="wt-d" type="date" max="${today}" value="${esc(d)}" data-bind="wtf" data-f="d"></div>
    <div class="field" style="flex:1;min-width:0"><label class="lbl" for="wt-kg">Masa (kg)</label><input class="input" id="wt-kg" inputmode="decimal" data-bind="wtf" data-f="kg" value="${esc(s.f.kg)}" placeholder="${last != null ? esc(fmtKg(last)) : 'np. 75,4'}" autocomplete="off" autofocus></div></div>
    <p class="note" id="wt-hint" aria-live="polite">${has ? `Na ten dzień jest już pomiar: ${fmtKg(DIET.wt[d])} kg. Zapis go zastąpi.` : 'Jeden pomiar na dzień. Najlepiej rano, po toalecie.'}</p>
    ${s.err ? `<p role="alert" style="margin:0;color:var(--bad);font-weight:600">${esc(s.err)}</p>` : ''}
    <div class="sheet-f"><button class="btn danger" data-act="wtDel" id="wt-del" style="flex:none" ${has ? '' : 'hidden'}>Usuń</button><button class="btn primary" data-act="wtSave">Zapisz</button></div>`;
};
function wtHint(){
  const s = topSheet(); if (!s || s.type !== 'wtAdd') return;
  const v = DIET.wt[s.f.d], el = $('#wt-hint'), del = $('#wt-del');
  if (el) el.textContent = v != null ? `Na ten dzień jest już pomiar: ${fmtKg(v)} kg. Zapis go zastąpi.` : 'Jeden pomiar na dzień. Najlepiej rano, po toalecie.';
  if (del) del.hidden = v == null;
}
SHEETS.wtList = () => {
  const days = wtDays().reverse(), show = days.slice(0, 120);
  return sheetHead('Pomiary masy ciała') + (days.length ? `<div class="exlist">${show.map((k, i) => {
    const v = DIET.wt[k], prev = days[i + 1], d = prev ? r1(v - DIET.wt[prev]) : null;
    return `<button class="wt-row" data-act="wtAdd" data-d="${k}"><span>${esc(fmtDate(keyToDate(k), {weekday:'short', day:'numeric', month:'short', year:'numeric'}))}</span><b>${fmtKg(v)} kg</b><span class="small muted">${d ? (d > 0 ? '+' : '') + fmtKg(d) : ''}</span></button>`;
  }).join('')}</div>${days.length > show.length ? `<p class="note">Pokazuję ${show.length} ostatnich z ${days.length} pomiarów.</p>` : ''}` : '<p class="note">Brak pomiarów.</p>') +
  `<div class="sheet-f"><button class="btn primary" data-act="wtAdd" data-d="">${svg('plus','i s')}Waga</button></div>`;
};
Object.assign(ACT, {
  wtRange(el){ ui.wtRange = el.dataset.v; render(); },
  wtList(){ openSheet({type:'wtList'}); },
  wtAdd(el){
    if (!dietCanEdit()) return;
    const d = el && el.dataset.d && dayKeyOk(el.dataset.d) ? el.dataset.d : dietToday(), v = DIET.wt[d];
    openSheet({type:'wtAdd', edit:v != null, f:{d, kg:v != null ? fmtKg(v) : ''}});
  },
  wtSave(){
    const s = topSheet(); if (!s || !dietCanEdit()) return;
    const d = s.f.d, kg = num(s.f.kg);
    if (!dayKeyOk(d) || d > dietToday()){ s.err = 'Wybierz datę – nie później niż dziś.'; renderSheet(); return; }
    if (kg == null || kg < WT_MIN || kg > WT_MAX){ s.err = `Masa: od ${WT_MIN} do ${WT_MAX} kg.`; renderSheet(); return; }
    DIET.wt[d] = r1(kg); persistDiet({wtPut:[d]});
    popSheet(); renderSheet(); render(); toast('Zapisano pomiar.');
  },
  wtDel(){
    const s = topSheet(); if (!s || !dietCanEdit()) return; const d = s.f.d; if (DIET.wt[d] == null) return;
    confirmBox('Usunąć pomiar?', `${fmtDate(keyToDate(d), {day:'numeric', month:'long', year:'numeric'})}: ${fmtKg(DIET.wt[d])} kg.`, 'Usuń', () => {
      delete DIET.wt[d]; persistDiet({wtDel:[d]}); popSheet(); render(); toast('Usunięto pomiar.');
    });
  },
});
Object.assign(BIND, { wtf(t){ const s = topSheet(); if (!s) return; s.f[t.dataset.f] = t.value; if (t.dataset.f === 'd') wtHint(); } });

/* ---------- kopiowanie i moje gotowe posiłki (etap 3.5) ---------- */
const dayEntries = k => Object.values(dayOf(k).meals).flat();
const cntTxt = n => `${n} ${pl(n, 'wpis', 'wpisy', 'wpisów')}`;
const shortDate = k => { const d = keyToDate(k); return `${d.getDate()}.${d.getMonth() + 1}`; };
const tplList = () => Object.values(DIET.tpl).sort((a, b) => (b.uses - a.uses) || (b.last - a.last) || a.n.localeCompare(b.n, 'pl'));
const outHTML = m => `<div><b class="num">${fmtN(r1(m.k))}</b><span>kcal</span></div><div><b class="num">${fmtN(r1(m.b))}</b><span>Białko</span></div><div><b class="num">${fmtN(r1(m.w))}</b><span>Węgle</span></div><div><b class="num">${fmtN(r1(m.t))}</b><span>Tłuszcz</span></div>`;
const errLine = s => s.err ? `<p role="alert" style="margin:0;color:var(--bad);font-weight:600">${esc(s.err)}</p>` : '';
// wpisy do skopiowania: cały dzień (posiłki z listy po kolei, na końcu „Inny posiłek”) albo jeden posiłek; kolejność w posiłku wg `o`
function copySource(s){
  const dm = dayOf(s.src).meals, ids = s.scope === 'meal' ? [s.meal] : [...MEALS.map(x => x[0]), ...Object.keys(dm).filter(m => !MEALS.some(x => x[0] === m))];
  return ids.flatMap(m => (dm[m] || []).slice().sort((a, b) => a.o - b.o).map(e => ({e, m})));
}
SHEETS.dietMealMenu = s => `${sheetHead(mealName(s.meal))}<p class="muted small" style="margin:0">${cntTxt((dayOf(s.day).meals[s.meal] || []).length)}</p>
  <div class="stack"><button class="btn" data-act="mealCopy" style="width:100%">Kopiuj na…</button><button class="btn" data-act="mealTpl" style="width:100%">Zapisz jako gotowy posiłek</button></div>`;
SHEETS.dietCopy = s => {
  const src = copySource(s), tot = sumOf(src.map(x => x.e));
  return sheetHead(s.scope === 'day' ? 'Kopiuj dzień' : 'Kopiuj: ' + mealName(s.meal)) + `
    <p class="muted small num" style="margin:0">${cntTxt(src.length)} · ${fmtG(tot.k)} kcal · z dnia ${esc(fmtDate(keyToDate(s.src).toISOString(), {day:'numeric', month:'long'}))}</p>
    <div class="field"><label class="lbl" for="dc-date">Skopiuj na dzień</label>
      <input class="input" id="dc-date" type="date" data-bind="dcDate" value="${esc(s.date)}" max="${dietMaxKey()}"${FIRE ? ` min="${dietMinKey()}"` : ''} aria-label="Data docelowa">
      <div class="chips" style="margin-top:8px"><button class="chip" data-act="dcDay" data-d="0">Na dziś</button><button class="chip" data-act="dcDay" data-d="-1">Na wczoraj</button><button class="chip" data-act="dcDay" data-d="1">Na jutro</button></div></div>
    ${s.scope === 'meal' ? `<div class="field"><span class="lbl">Do posiłku</span><div class="chips" role="group" aria-label="Posiłek docelowy">${MEALS.map(([m, nm]) => `<button class="chip" data-act="dcMeal" data-meal="${m}" aria-pressed="${m === s.tmeal}">${esc(nm)}</button>`).join('')}</div></div>`
      : '<p class="note">Wpisy dopiszą się do tego, co już jest w dniu docelowym. Wpisy z usuniętych posiłków trafią do pierwszego posiłku z listy.</p>'}
    ${errLine(s)}
    <div class="sheet-f"><button class="btn primary" data-act="dcGo">Kopiuj</button></div>`;
};
// mnożnik gotowego posiłku: g i q × mnożnik (sztuki: g = q × porcja), makro × mnożnik, zaokrąglenia jak w części 1
const TPL_MULTS = [0.5, 1, 1.5, 2];
function tplScale(t, f){
  return t.items.map(it => {
    const o = {...it, k:r1(it.k * f), b:r1(it.b * f), w:r1(it.w * f), t:r1(it.t * f)};
    if (it.q && it.pg){ o.q = round2(it.q * f); o.g = r1(o.q * it.pg); } else if (it.g) o.g = r1(it.g * f);
    return o;
  });
}
const tplBad = sc => sc.some(o => (o.g != null && (o.g > DLIM.qty || o.g < 0.1)) || (o.q != null && o.q < 0.01));
const tplLine = o => `<div class="tp-ing"><span><span class="n">${esc(o.n)}</span>${entryQty(o) ? `<span class="m num">${esc(entryQty(o))}</span>` : ''}</span><span class="k num">${fmtG(o.k)} kcal</span></div>`;
SHEETS.dietTpl = s => {
  const t = DIET.tpl[s.tid]; if (!t) return sheetHead('Gotowy posiłek') + '<p class="muted" style="margin:0">Tego gotowego posiłku już nie ma.</p>';
  return sheetHead(t.n) + `<p class="muted small num" style="margin:0">${t.items.length} ${pl(t.items.length, 'składnik', 'składniki', 'składników')}</p>
    <div id="tp-list"></div>
    <div class="field"><span class="lbl">Mnożnik porcji</span><div class="tp-mult"><div class="chips" role="group" aria-label="Mnożnik">${TPL_MULTS.map(v => `<button class="chip" data-act="tplMult" data-v="${v}" aria-pressed="${s.mult === v}">×${fmtN(v)}</button>`).join('')}</div>
      <input class="input" id="tp-m" inputmode="decimal" data-bind="tplMult" value="${esc(s.mult != null ? fmtN(s.mult) : '')}" aria-label="Własny mnożnik" autocomplete="off"></div></div>
    <div class="field"><span class="lbl">Posiłek</span><div class="chips" role="group" aria-label="Posiłek">${MEALS.map(([m, nm]) => `<button class="chip" data-act="dqMeal" data-meal="${m}" aria-pressed="${m === s.meal}">${esc(nm)}</button>`).join('')}</div></div>
    <div class="dt-out" id="tp-out" aria-live="polite"></div>
    <div class="row"><button class="btn sm" data-act="tplEdit">Edytuj</button><button class="btn danger sm" data-act="tplDel">Usuń</button></div>
    <div class="sheet-f"><button class="btn primary" id="tp-go" data-act="tplUse">Dodaj</button></div>`;
};
function tplOut(s){
  const t = DIET.tpl[s.tid], out = $('#tp-out'), list = $('#tp-list'), go = $('#tp-go'); if (!t || !out) return;
  const ok = s.mult >= 0.1 && s.mult <= 10, sc = ok ? tplScale(t, s.mult) : null, bad = !ok || tplBad(sc);
  if (list) list.innerHTML = (sc || t.items).map(tplLine).join('');
  out.innerHTML = bad ? `<p class="muted small" style="grid-column:1/-1;margin:0">${!ok ? 'Mnożnik: od 0,1 do 10.' : `Któryś składnik wyszedłby poza zakres ilości (do ${DLIM.qty}).`}</p>` : outHTML(sumOf(sc));
  if (go) go.disabled = bad;
}
SHEETS.dietTplEdit = s => `${sheetHead(s.tid ? 'Edytuj gotowy posiłek' : 'Nowy gotowy posiłek')}
  <div class="field"><label class="lbl" for="te-n">Nazwa</label><input class="input" id="te-n" maxlength="${TPL_NAME_MAX}" data-bind="tplName" value="${esc(s.n)}" placeholder="np. Owsianka z bananem" autocomplete="off"></div>
  <div><span class="lbl">Składniki · ${s.items.length}/${TPL_ITEMS}</span>
    ${s.items.length ? s.items.map((it, i) => `<div class="tp-ing"><button class="tp-ed" data-act="tplItemEdit" data-i="${i}" ${it.pid && it.g ? '' : 'disabled'}><span class="n">${esc(it.n)}</span><span class="m num">${esc(entryQty(it)) || 'bez ilości'} · ${fmtG(it.k)} kcal</span></button><span></span><button class="iconbtn" data-act="tplItemDel" data-i="${i}" aria-label="Usuń składnik: ${esc(it.n)}">${svg('x')}</button></div>`).join('') : '<p class="muted small" style="margin:6px 0 0">Nie ma jeszcze składników.</p>'}</div>
  <button class="btn" data-act="tplItemAdd" ${s.items.length >= TPL_ITEMS ? 'disabled' : ''} style="width:100%">${svg('plus', 'i s')}Dodaj składnik</button>
  <div class="dt-out" aria-live="polite">${outHTML(sumOf(s.items))}</div>
  ${errLine(s)}
  <div class="sheet-f"><button class="btn primary" data-act="tplSave">Zapisz</button></div>`;
Object.assign(ACT, {
  toastClose(){ if (toastErrOn) toastErrEnd(); },   // D8: zamknięcie może przyjść z pointerup (niżej) albo z click; drugie nic nie robi
  toastUndo(){ const fn = undoFn; undoFn = null; const t = $('#toast'); t.classList.remove('show', 'act'); if (fn) fn(); },
  dietMealMenu(el){ openSheet({type:'dietMealMenu', meal:el.dataset.meal, day:dietKey()}); },
  mealCopy(){
    const s = topSheet(), today = dietToday(); popSheet();
    openSheet({type:'dietCopy', scope:'meal', src:s.day, meal:s.meal, tmeal:MEALS.some(x => x[0] === s.meal) ? s.meal : MEALS[0][0], date:s.day === today ? '' : today, err:''});
  },
  dietCopyDay(){ const key = dietKey(); if (!dayEntries(key).length) return; openSheet({type:'dietCopy', scope:'day', src:key, meal:null, tmeal:null, date:key === dietToday() ? '' : dietToday(), err:''}); },
  dcDay(el){ const s = topSheet(); s.date = shiftKey(dietToday(), +el.dataset.d); const i = $('#dc-date'); if (i) i.value = s.date; },
  dcMeal(el){ const s = topSheet(); s.tmeal = el.dataset.meal; $$('[data-act="dcMeal"]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.meal === s.tmeal))); },
  dcGo(){
    const s = topSheet(), today = dietToday(), d = s.date, fail = m => { s.err = m; renderSheet(); };
    if (!dayKeyOk(d)) return fail('Wybierz datę docelową.');
    if (d > dietMaxKey()) return fail(`Można kopiować najwyżej ${DIET_AHEAD} dni do przodu.`);
    if (d < dietMinKey()) return fail(`Można kopiować tylko na ostatnie ${DIET_WINDOW} dni.`);
    if (s.scope === 'day' && d === s.src) return fail('Wybierz inny dzień niż źródłowy – kopia na ten sam dzień podwoiłaby wpisy.');
    if (s.scope === 'meal' && d === s.src && s.tmeal === s.meal) return fail('Wybierz inny posiłek albo inny dzień.');
    const src = copySource(s); if (!src.length) return fail('Nie ma czego kopiować.');
    const first = MEALS[0][0], base = Date.now(), ids = [], st = stampGoal(d), day = dayW(d);
    src.forEach(({e, m}, i) => {
      const tm = s.scope === 'meal' ? s.tmeal : MEALS.some(x => x[0] === m) ? m : first, c = {...clone(e), id:uid(), o:base + i};
      (day.meals[tm] ||= []).push(c); ids.push(c.id);
    });
    persistDay(d, ids, [], undefined, st);   // tylko nowe wpisy; `tr` i cel dnia źródłowego nie są kopiowane
    clearSheets(); renderSheet(); ui.dietDay = d === today ? null : d; render();
    toastUndo('Skopiowano ' + cntTxt(ids.length), () => {
      const dd = dayW(d); for (const m of Object.keys(dd.meals)) dd.meals[m] = dd.meals[m].filter(x => !ids.includes(x.id));
      persistDay(d, [], ids); render();
    });
  },
  mealTpl(){
    const s = topSheet(); if (!dietCanEdit()) return;
    const items = (dayOf(s.day).meals[s.meal] || []).slice().sort((a, b) => a.o - b.o).map(tplItem);
    clearSheets(); openSheet({type:'dietTplEdit', tid:null, n:(mealName(s.meal) + ' ' + shortDate(s.day)).slice(0, TPL_NAME_MAX), items, err:''});
  },
  dtTab(el){ const s = topSheet(); if (s.tab === el.dataset.v) return; s.tab = el.dataset.v; renderSheet(); },
  tplNew(){
    if (!dietCanEdit()) return;
    if (Object.keys(DIET.tpl).length >= TPL_MAX){ toast(`Możesz mieć do ${TPL_MAX} gotowych posiłków.`); return; }
    openSheet({type:'dietTplEdit', tid:null, n:'', items:[], err:''});
  },
  tplOpen(el){
    const s = topSheet(); if (!DIET.tpl[el.dataset.id]) return;
    openSheet({type:'dietTpl', tid:el.dataset.id, mult:1, meal:MEALS.some(x => x[0] === s.meal) ? s.meal : MEALS[0][0], day:sDay(s)});
  },
  tplMult(el){
    const s = topSheet(); s.mult = +el.dataset.v; const i = $('#tp-m'); if (i) i.value = fmtN(s.mult);
    $$('[data-act="tplMult"]').forEach(b => b.setAttribute('aria-pressed', String(+b.dataset.v === s.mult))); tplOut(s);
  },
  tplUse(){
    const s = topSheet(), t = DIET.tpl[s.tid]; if (!t || !dietCanEdit()) return;
    if (!(s.mult >= 0.1 && s.mult <= 10)) return;
    const sc = tplScale(t, s.mult); if (tplBad(sc)) return;
    const key = sDay(s), st = stampGoal(key), base = Date.now(), day = dayW(key), put = [], ids = [];
    sc.forEach((it, i) => {
      const id = uid(); (day.meals[s.meal] ||= []).push({...it, id, o:base + i}); ids.push(id);
      const m = it.pid ? DIET.mine.find(p => p.id === it.pid) : null; if (m && !put.includes(m.id)){ m.uses++; m.last = base; put.push(m.id); }
    });
    t.uses++; t.last = base;
    persistDay(key, ids, [], undefined, st); persistDiet({put, tplPut:[t.id]});
    backToAdd(s.meal, key, t.n);
  },
  tplEdit(){ const s = topSheet(), t = DIET.tpl[s.tid]; if (!t || !dietCanEdit()) return; openSheet({type:'dietTplEdit', tid:t.id, n:t.n, items:clone(t.items), err:''}); },
  tplDel(){
    const s = topSheet(), t = DIET.tpl[s.tid]; if (!t || !dietCanEdit()) return;
    confirmBox('Usunąć gotowy posiłek?', `„${t.n}” zniknie z listy gotowych posiłków. Wpisy w dziennikach zostają.`, 'Usuń', () => {
      delete DIET.tpl[t.id]; persistDiet({tplDel:[t.id]}); popSheet(); render(); toast('Usunięto gotowy posiłek.');
    });
  },
  tplItemAdd(){ openSheet({type:'dietAdd', meal:null, q:'', day:dietKey(), toTpl:true, tab:'p'}); },
  tplItemEdit(el){
    const s = topSheet(), i = +el.dataset.i, it = s.items[i]; if (!it || !it.pid || !(it.g > 0)) return;
    openDietQty({meal:null, pid:it.pid, entry:clone(it), entryId:'tpl', g:it.g, toTpl:true, tplIdx:i});
  },
  tplItemDel(el){ const s = topSheet(); s.items.splice(+el.dataset.i, 1); renderSheet(); },
  tplSave(){
    const s = topSheet(); if (!dietCanEdit()) return;
    const n = s.n.trim().slice(0, TPL_NAME_MAX), fail = m => { s.err = m; renderSheet(); };
    if (!n) return fail('Podaj nazwę gotowego posiłku.');
    if (!s.items.length) return fail('Dodaj co najmniej jeden składnik.');
    if (s.items.length > TPL_ITEMS) return fail(`Gotowy posiłek może mieć do ${TPL_ITEMS} składników – usuń nadmiar.`);
    if (!s.tid && Object.keys(DIET.tpl).length >= TPL_MAX) return fail(`Możesz mieć do ${TPL_MAX} gotowych posiłków.`);
    const old = s.tid ? DIET.tpl[s.tid] : null, id = s.tid || 't-' + uid();
    DIET.tpl[id] = {id, n, items:s.items.map(tplItem), uses:old ? old.uses : 0, last:old ? old.last : 0};
    persistDiet({tplPut:[id]});
    popSheet(); renderSheet(); render(); toast('Zapisano gotowy posiłek.');
  },
});
Object.assign(BIND, {
  dcDate(t){ topSheet().date = t.value; },
  tplName(t){ topSheet().n = t.value; },
  tplMult(t){
    const s = topSheet(), v = num(t.value); s.mult = v != null && v > 0 ? v : null;
    $$('[data-act="tplMult"]').forEach(b => b.setAttribute('aria-pressed', String(+b.dataset.v === s.mult))); tplOut(s);
  },
});

function route(){
  const h = location.hash.replace('#', '');
  ui.tab = TABS.some(t => t.id === h) ? h : 'trening';
  if (ui.tab !== 'plany') ui.openItem = null;
  render(); scrollTo(0, 0);
}
addEventListener('hashchange', route);
ui.showWorkout = !!ACTIVE;
route();
initStore();
