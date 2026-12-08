/* ====================== zapis: konto claude.ai lub ta przeglądarka ====================== */
function persist(){
  if (store.mode === 'fire'){
    if (!FOLDER) return;
    zLast = ZP.diff(zLast, S, Z.q, Date.now(), Z.kn); ZP.store(LS, FOLDER.id, Z, Z, S);   // co się zmieniło od ostatniego zapisu → kolejka; kolejka i stan idą do localStorage jedną funkcją (łączy się z drugą kartą)
    if (FB.db){ clearTimeout(store.t); store.t = setTimeout(flush, 600); }
    return;
  }
  const k = lsKey('state'); if (k) LS.set(k, S);
  if (store.mode === 'cloud'){ store.dirty = true; clearTimeout(store.t); store.t = setTimeout(flush, 600); }
}
/* ---------- zapis w bazie Firebase: scalający, po pozycjach, z kolejką i ponawianiem ---------- */
const zStateRef = fid => FB.doc(FB.db, 'folders', fid, 'data', 'state');
const zCur = fid => (FOLDER && FOLDER.id === fid ? Z : null);   // bieżące Z konta fid; konto zamknięte albo otwarte od nowa = null (stare Z nie dotyka localStorage)
const zUnDel = v => v && typeof v === 'object' ? (v.__del ? FB.deleteField() : Array.isArray(v) ? v.map(zUnDel) : Object.fromEntries(Object.entries(v).map(([k, x]) => [k, zUnDel(x)]))) : v;
function zFailed(fid, quiet, e){
  techErr('zapis planów', e); zBusy.free(fid);
  if (!quiet && !zWarned){ zWarned = true; toastErr('Nie udało się zapisać zmian na koncie. Spróbuję ponownie.'); }
  clearTimeout(zRetryT); zRetryT = setTimeout(flushFire, ZP.backoff(zRetryN++));
}
/* A6g: transakcja zapisu z limitem czasu. Zawieszona transakcja (sieć bez internetu, uśpiona karta) nie trzyma blokady zBusy do przeładowania strony:
   po ZTX_MS blokada jest zwolniona, kolejka zostaje w localStorage, ponowienie jak po błędzie (zFailed) albo przy następnym wyzwoleniu (zmiana, 'online', migawka).
   Spóźniony wynik jest bezpieczny: done(r, false) rozlicza go (ZP.settleTx / ZP.afterMirror zdejmują tylko wpisy o tym samym znaczniku), ale nie dotyka
   blokady (może ją już trzymać nowsza transakcja) ani nie wyzwala kolejnej wysyłki. */
let ZTX_MS = 20000;
function zRun(fid, fn, done, quiet){
  let live = true;
  const t = setTimeout(() => { if (live){ live = false; zFailed(fid, quiet, {code:'timeout'}); } }, ZTX_MS);
  FB.runTransaction(FB.db, fn).then(r => { clearTimeout(t); const now = live; live = false; done(r, now); },
    e => { clearTimeout(t); if (live){ live = false; zFailed(fid, quiet, e); } });
}
function zHoldToast(){ if (zHoldWarned) return; zHoldWarned = true; toastErr('To konto ma nieznany układ danych. Nie zapisuję do niego; plany zostają w tej przeglądarce, spróbuję po kolejnym odczycie.'); }
function flushFire(){
  if (!fireOn() || ZP.emptyQ(Z.q)) return;
  // A6f: bez sieci nic nie wysyłamy (żadnego zapisu czekającego w IndexedDB SDK, który dotarłby później bez warunku) – kolejka czeka w localStorage, wysyłka po 'online'
  if (typeof navigator !== 'undefined' && navigator.onLine === false) return;
  const z = Z, fid = FOLDER.id, ref = zStateRef(fid);
  if (!zBusy.take(fid)) return;
  if (ZP.onlyMirror(z.q)){ flushMirror(z, fid, ref); return; }   // zostało tylko odświeżenie lustra starego układu
  const q0 = JSON.stringify(z.q);
  // migawka stanu i kolejki z chwili wysyłki: funkcja transakcji rusza po await i może być powtórzona (konflikt) – do tego czasu S może należeć do innego konta
  // (openFolder) albo mieć nowsze zmiany; zapis liczy się spójnie z tej migawki, a ZP.afterTx na żywym z zdejmuje tylko wpisy o tym samym znaczniku
  const S0 = clone(S), z0 = {q:clone(z.q), kn:clone(z.kn)};
  // Zapis kolejki = JEDNA transakcja (plan A6f): odczyt dokumentu, scalenie z kolejką (ZP.txPlan – zapisuje tylko to, co nowsze niż w bazie),
  // zapis zmienionych pól (mergeFields) albo całego dokumentu (migracja / naprawa po starej karcie). Przy konflikcie SDK powtarza funkcję na świeżym dokumencie.
  zRun(fid, async tx => {
    const snap = await tx.get(ref);
    const r = ZP.txPlan(snap.exists() ? snap.data() : null, S0, z0, Date.now(), d => normalize(d), p => normalize({plans:[p]}).plans[0] || p);
    if (r.kind === 'v3') tx.set(ref, zUnDel(r.data), {mergeFields:r.fields});
    else if (r.kind === 'full') tx.set(ref, r.doc);
    return r;
  }, (r, live) => {
    if (!live){ if (r.kind !== 'hold') ZP.settleTx(LS, fid, zCur(fid), z, r, Date.now(), S); return; }   // spóźniony wynik po limicie czasu: tylko rozliczenie kolejki
    if (r.kind === 'hold'){ zBusy.free(fid); zHoldToast(); return; }   // dokument nieznanego kształtu (bez plans i pm): nie nadpisujemy go, zmiany czekają w kolejce; ponowienie po kolejnym odczycie z bazy
    // po zatwierdzeniu: wysłane i przegrane wpisy schodzą z kolejki; kolejka i stan idą do localStorage tylko, gdy z jest nadal bieżącym Z (ZP.settleTx, zCur)
    ZP.settleTx(LS, fid, zCur(fid), z, r, Date.now(), S); zBusy.free(fid); zRetryN = 0; zWarned = false;
    if (r.kind !== 'none') syncShares();
    if (r.notes.some(n => n.t === 'remote-later')) toast('Zmiana z drugiego urządzenia była nowsza i zastąpiła Twoją zmianę tego samego planu.');
    if (r.warn && !zSizeWarned){ zSizeWarned = true; toastErr('Plany zbliżają się do limitu rozmiaru konta (1 MB). Zapis może się nie udać – usuń nieużywane plany.'); }   // rozmiar dokumentu z transakcji + dane zapisu (górne oszacowanie)
    if (r.mirrorSkipped && !zMirrorWarned){ zMirrorWarned = true; toast('Plany są bardzo duże: starsza wersja strony na innym urządzeniu nie zobaczy ich w całości.'); }
    if (r.repaired) toast('Starsza wersja strony zapisała dane na innym urządzeniu. Scaliłem je z danymi na tym urządzeniu.');
    if (FOLDER && FOLDER.id === fid && !ZP.emptyQ(Z.q) && (Z !== z || JSON.stringify(z.q) !== q0)) flushFire();   // dalej tylko, gdy kolejka się zmieniła (bez pętli transakcji)
  });
}
/* Lustro starego układu (plans/custom dla starych kart) zapisuje osobna transakcja: czyta dokument i zapisuje lustro tylko, gdy dokument ma `full`
   (nie jest zapisem starej karty). Zwykły zapis scalający lustra nie dotyka, więc nie nadpisze planów dodanych przez starą kartę tuż przed nim. */
function flushMirror(z, fid, ref){
  const m = z.q.m;
  zRun(fid, async tx => {
    const snap = await tx.get(ref), p = ZP.mirrorPatch(snap.exists() ? snap.data() : null);
    if (p.action === 'set') tx.update(ref, {plans:p.plans, custom:p.custom});
    else if (p.action === 'drop') tx.update(ref, {plans:FB.deleteField(), custom:FB.deleteField()});   // za duży dokument: stare lustro znika
    return p;
  }, (p, live) => {
    ZP.afterMirror(z, m); ZP.store(LS, fid, zCur(fid), z, S, {m});
    if (!live) return;                                                                                   // spóźniony wynik po limicie czasu: blokady nie ruszamy
    zBusy.free(fid); zRetryN = 0; zWarned = false;
    if (p.tooBig && !zMirrorWarned){ zMirrorWarned = true; toast('Plany są bardzo duże: starsza wersja strony na innym urządzeniu nie zobaczy ich w całości.'); }
    if (FOLDER && FOLDER.id === fid && !ZP.emptyQ(Z.q)) flushFire();
  }, true);
}
async function flush(){
  if (store.mode === 'fire'){ flushFire(); return; }
  if (store.mode !== 'cloud' || !store.dirty) return;
  if (store.writing){ clearTimeout(store.t); store.t = setTimeout(flush, 400); return; }
  store.writing = true; store.dirty = false;
  try { await store.ref.set(clone(S)); }
  catch (e){
    techErr('zapis planów', e);
    if (e && e.code === 'unavailable'){ store.dirty = true; store.t = setTimeout(flush, 1500 + Math.random() * 1500); }
    else toastErr('Nie udało się zapisać zmian na koncie. Zostały w tej przeglądarce.');
  }
  finally { store.writing = false; }
}
// odświeżenie widoku po zmianie z bazy: nie w trakcie wpisywania (dane są już w S, widok dogoni po zejściu z pola)
function zRenderSoon(){
  const a = document.activeElement;
  if (a && /^(INPUT|TEXTAREA)$/.test(a.tagName) && a.closest && a.closest('#view, #sheet')){ clearTimeout(zRenderT); zRenderT = setTimeout(zRenderSoon, 1200); return; }
  render();
}
function commit(){ persist(); render(); }
function saveActive(){ if (ACTIVE){ ACTIVE.updatedAt = Date.now(); LS.set('dz.active', ACTIVE); pushActive(); } else LS.del('dz.active'); }
/* ---------- trwający trening w bazie: folders/{id}/sessions/_active ----------
   Dokument nie ma pola `date`, więc nie trafia do historii (zapytanie sortuje po dacie); dodatkowo jest odfiltrowany.
   Każde urządzenie z tym folderem widzi trening w toku i może go dokończyć; wygrywa nowsza zmiana (updatedAt). */
const ACTIVE_DOC = '_active';
const SESS_LIMIT = 1000;   // E6-04: tyle najnowszych treningów wczytuje nasłuch; kopia i eksport pobierają wszystkie osobnym zapytaniem (bkSessions)
let unsubActive = null, activeT = null, activePending = null;
const fireOn = () => store.mode === 'fire' && FOLDER && FB.db;
const activeRef = fid => FB.doc(FB.db, 'folders', fid, 'sessions', ACTIVE_DOC);
function pushActive(now){
  if (!fireOn() || !ACTIVE) return;
  if (!ACTIVE.folder) ACTIVE.folder = FOLDER.id;
  if (ACTIVE.folder !== FOLDER.id) return;
  const fid = FOLDER.id;
  clearTimeout(activeT);
  activePending = () => {
    activeT = activePending = null;
    if (!ACTIVE || !FOLDER || FOLDER.id !== fid || ACTIVE.folder !== fid) return;
    const id = ACTIVE.id;
    FB.setDoc(activeRef(fid), {kind:'active', updatedAt:ACTIVE.updatedAt || Date.now(), active:clone(ACTIVE)}).then(() => LS.set('dz.activeSeen', id)).catch(() => {});
  };
  if (now) activePending(); else activeT = setTimeout(activePending, 1200);   // wpisywanie ciężaru = wiele zmian, zapis zbiorczy
}
// zmiana folderu przy treningu w toku: wolno, jeśli trening jest już bezpiecznie w bazie (zostaje tam i wróci po otwarciu folderu)
function activeBlocksSwitch(){
  if (ui.restoring){ toast('Trwa przywracanie kopii. Poczekaj na koniec.'); return true; }
  if (!ACTIVE) return false;
  if (fireOn() && ACTIVE.folder === FOLDER.id && LS.get('dz.activeSeen', null) === ACTIVE.id && !activePending){ ACTIVE = null; LS.del('dz.active'); ui.showWorkout = false; releaseWake(); renderWorkout(); return false; }
  toast('Najpierw zakończ albo odrzuć trening w toku.'); return true;
}
function flushActive(){ if (activePending){ clearTimeout(activeT); activePending(); } }
function dropRemoteActive(fid){
  clearTimeout(activeT); activeT = activePending = null;
  if (fid && store.mode === 'fire' && FB.db) FB.deleteDoc(activeRef(fid)).catch(() => {});
}
function clearLocalActive(msg){
  ACTIVE = null; LS.del('dz.active'); ui.showWorkout = false; releaseWake();
  if (topSheet() && topSheet().type === 'finish'){ clearSheets(); renderSheet(); }
  render(); renderWorkout(); if (msg) toast(msg);
}
function watchActive(fid){
  if (unsubActive) unsubActive();
  if (ACTIVE && !ACTIVE.folder) ACTIVE.folder = fid;   // trening sprzed tej wersji należy do otwartego folderu
  unsubActive = FB.onSnapshot(activeRef(fid), snap => {
    if (!FOLDER || FOLDER.id !== fid || snap.metadata.hasPendingWrites) return;
    const mine = ACTIVE && ACTIVE.folder === fid;
    if (!snap.exists()){
      if (snap.metadata.fromCache) return;
      if (mine && LS.get('dz.activeSeen', null) === ACTIVE.id) clearLocalActive('Trening zakończono na innym urządzeniu.');
      else if (mine) pushActive(true);   // trening zaczęty bez internetu: wysyłamy go teraz
      return;
    }
    const d = snap.data() || {}, R = d.active; if (!R || !R.id) return;
    if (SESS.some(s => s.id === R.id)){ dropRemoteActive(fid); if (mine && ACTIVE.id === R.id) clearLocalActive(); return; }   // już zapisany w historii
    if (ACTIVE && ACTIVE.folder && ACTIVE.folder !== fid) return;
    if (mine && ACTIVE.id === R.id && (ACTIVE.updatedAt || 0) >= (d.updatedAt || 0)){ LS.set('dz.activeSeen', R.id); if ((ACTIVE.updatedAt || 0) > (d.updatedAt || 0)) pushActive(true); return; }
    if (mine && ACTIVE.id !== R.id && (ACTIVE.updatedAt || 0) > (d.updatedAt || 0)){ pushActive(true); return; }
    const a = document.activeElement;
    if (ui.showWorkout && a && /^(INPUT|TEXTAREA)$/.test(a.tagName) && a.closest('#workout')){ setTimeout(() => { if (FOLDER && FOLDER.id === fid) watchActive(fid); }, 1500); return; }   // nie przerywamy wpisywania
    if (mine && ACTIVE.id !== R.id && LS.get('dz.activeSeen', null) !== ACTIVE.id && ACTIVE.ex.some(x => x.sets.some(q => q.done))){ saveSession(buildSession()); toast('Wcześniejszy trening z tego urządzenia zapisano w historii.'); }   // dwa treningi naraz: nic nie ginie
    ACTIVE = {...R, folder:fid}; LS.set('dz.active', ACTIVE); LS.set('dz.activeSeen', R.id);
    render(); if (ui.showWorkout) renderWorkout();
  }, () => {});
}
/* ---------- treningi niewysłane do bazy (A6, E1-10): lista identyfikatorów w pamięci przeglądarki, osobna dla konta ----------
   Trening trafia na listę przed wysłaniem i schodzi z niej, gdy baza go potwierdzi. Odczyt z bazy dokłada do historii treningi z listy,
   których serwer nie ma, i wysyła je ponownie (ZP.mergeSessions). deleteSession zdejmuje id z listy, więc usunięty trening nie wraca. */
const sessKey = ZP.sessKey;
const sessUnsent = fid => { const v = LS.get(sessKey(fid), []); return Array.isArray(v) ? v.filter(x => typeof x === 'string') : []; };
const sessMark = (fid, id) => { const l = sessUnsent(fid); if (!l.includes(id)) LS.set(sessKey(fid), [...l, id]); };
const sessUnmark = (fid, id) => { const l = sessUnsent(fid); if (l.includes(id)) LS.set(sessKey(fid), ZP.without(l, id)); };
const sessFlight = new Set();
let sessFails = 0, sessWarned = false, sessRetryT = null;
function sessSend(s, fid){
  if (sessFlight.has(s.id)) return;
  sessFlight.add(s.id);
  FB.setDoc(FB.doc(FB.db, 'folders', fid, 'sessions', s.id), clone(s)).then(() => {
    sessFlight.delete(s.id); sessFails = 0; sessWarned = false; sessUnmark(fid, s.id);
  }, e => {
    sessFlight.delete(s.id); techErr('zapis treningu', e);
    if (!sessWarned){ sessWarned = true; toastErr('Trening zapisany w tej przeglądarce. Wyślę go na konto, gdy się uda.'); }
    clearTimeout(sessRetryT); sessRetryT = setTimeout(() => sessResend(fid), ZP.backoff(sessFails++));
  });
}
function sessResend(fid, only){   // ponowna wysyłka niewysłanych (po odczycie z bazy, po błędzie, po powrocie sieci)
  if (!FOLDER || FOLDER.id !== fid || !FB.db || store.mode !== 'fire') return;
  for (const id of sessUnsent(fid)){
    if (only && !only.includes(id)) continue;
    const s = SESS.find(x => x.id === id);
    if (s) sessSend(s, fid);   // bez treningu w pamięci id zostaje na liście (zdejmuje je potwierdzenie serwera albo usunięcie treningu)
  }
}
async function saveSession(s){
  SESS = [s, ...SESS.filter(x => x.id !== s.id)];
  const k = lsKey('sessions'); if (k) LS.set(k, SESS);
  if (store.mode === 'fire' && FOLDER){
    sessMark(FOLDER.id, s.id);   // na liście niewysłanych, dopóki baza nie potwierdzi (A6, E1-10)
    if (FB.db) sessSend(s, FOLDER.id);
    return;
  }
  if (store.mode === 'cloud'){
    try { await store.col.doc(s.id).set(s); }
    catch (e){ toastErr(e && e.code === 'quota_exceeded' ? 'Brak miejsca na koncie na kolejne treningi.' : 'Trening zapisany tylko w tej przeglądarce.'); }
  }
}
/* Przywracanie z kopii (E6-06): lista treningów dopisana do pamięci JEDEN raz (saveSession przy każdym treningu zapisywał całą listę: 1000 treningów = kilkanaście sekund
   bez znaku życia), do bazy idą paczki po SESS_BATCH w jednym zapisie, a postęp trafia do funkcji `progress`. Niewysłane id są na liście niewysłanych (jednym zapisem),
   więc to, czego paczka nie zdążyła, wyśle sessResend (jak przy pojedynczym zapisie). Zwraca liczbę treningów, które baza potwierdziła, albo null poza trybem „fire”. */
const SESS_BATCH = 100, SESS_BATCH_MS = 30000;
const sessUnmarkMany = (fid, ids) => { const l = sessUnsent(fid), out = l.filter(x => !ids.includes(x)); if (out.length !== l.length) LS.set(sessKey(fid), out); };
async function saveSessions(list, progress){
  if (!list.length) return null;
  const ids = new Set(list.map(s => s.id));
  SESS = sortSess([...list, ...SESS.filter(x => !ids.has(x.id))]);
  const k = lsKey('sessions'); if (k) LS.set(k, SESS);
  const total = list.length; let done = 0;
  if (progress) progress(0, total);
  if (store.mode === 'fire' && FOLDER){
    const fid = FOLDER.id;
    LS.set(sessKey(fid), [...new Set([...sessUnsent(fid), ...ids])]);   // na liście niewysłanych, dopóki baza nie potwierdzi
    if (!FB.db) return 0;
    for (let i = 0; i < total; i += SESS_BATCH){
      const part = list.slice(i, i + SESS_BATCH);
      try {
        const bt = FB.writeBatch(FB.db);
        for (const s of part) bt.set(FB.doc(FB.db, 'folders', fid, 'sessions', s.id), clone(s));
        await withTimeout(bt.commit(), SESS_BATCH_MS);
        sessUnmarkMany(fid, part.map(s => s.id)); done += part.length;
        if (progress) progress(done, total);
      } catch {
        if (!sessWarned){ sessWarned = true; toast('Treningi przywrócone w tej przeglądarce. Wyślę je do bazy, gdy się uda.'); }
        clearTimeout(sessRetryT); sessRetryT = setTimeout(() => sessResend(fid), ZP.backoff(sessFails++));
        return done;
      }
    }
    return done;
  }
  if (store.mode === 'cloud'){
    for (const s of list){
      try { await store.col.doc(s.id).set(s); } catch (e){ toast(e && e.code === 'quota_exceeded' ? 'Brak miejsca na koncie na kolejne treningi.' : 'Trening zapisany tylko w tej przeglądarce.'); break; }
      done++; if (progress && done % 10 === 0) progress(done, total);
    }
  }
  return null;
}
// E6-04: wszystkie treningi konta (kopia i eksport): osobne zapytanie bez limitu 1000, jak dni diety; treningi niewysłane z tego urządzenia dochodzą z pamięci
// pobranie kolekcji z SERWERA (pamięć podręczna bazy mogłaby dać niepełną listę); wynik z pamięci podręcznej albo błąd = wyjątek, a wołający mówi, że kopia może być niepełna
async function bkGetDocs(col){
  const snap = await withTimeout((FB.getDocsFromServer || FB.getDocs)(col), 90000);
  if (snap && snap.metadata && snap.metadata.fromCache) throw new Error('z pamięci podręcznej');
  return snap;
}
async function bkSessions(fid){
  const snap = await bkGetDocs(FB.collection(FB.db, 'folders', fid, 'sessions'));
  const map = new Map();
  for (const d of snap.docs){ if (d.id === ACTIVE_DOC) continue; const x = d.data(); if (x && typeof x === 'object' && x.date) map.set(d.id, {...x, id:d.id}); }
  for (const s of SESS) if (s && s.id) map.set(s.id, s);   // wersja z tego urządzenia (niewysłana albo świeżo zmieniona) wygrywa
  return sortSess([...map.values()]);
}
async function deleteSession(id){
  SESS = SESS.filter(x => x.id !== id);
  const k = lsKey('sessions'); if (k) LS.set(k, SESS);
  if (store.mode === 'fire' && FOLDER){ sessUnmark(FOLDER.id, id); if (FB.db) FB.deleteDoc(FB.doc(FB.db, 'folders', FOLDER.id, 'sessions', id)).catch(() => toastErr('Nie udało się usunąć treningu z konta.')); return; }   // usunięty trening schodzi z listy niewysłanych, więc nie wróci
  if (store.mode === 'cloud'){ try { await store.col.doc(id).delete(); } catch { toastErr('Nie udało się usunąć treningu z konta.'); } }
}
// powrót sieci albo ukrycie karty: wyślij, co czeka w kolejce (plany i treningi)
addEventListener('online', () => { if (store.mode === 'fire' && FOLDER){ zRetryN = 0; sessFails = 0; flushFire(); sessResend(FOLDER.id); } });
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden' && store.mode === 'fire'){ clearTimeout(store.t); flushFire(); } });
/* ---------- foldery osób w bazie Firebase ---------- */
const FB = {};
let unsubState = null, unsubSess = null;
/* App Check (A7) i skrypt reCAPTCHA. SDK 10.14.1 nie obsługuje błędu pobrania skryptu (jest tylko onload, brak onerror), a obietnica tokenu jest zapamiętana w stanie
   aplikacji: gdy skryptu nie ma (tryb samolotowy, blokada, słaby zasięg), każde pobranie tokenu wisi do przeładowania strony, a logowanie i baza czekają na ten token –
   start offline stawał (zlecenie A7a). Dlatego skrypt pobieramy sami i uruchamiamy App Check dopiero, gdy jest; bez niego aplikacja startuje jak przed A7,
   a App Check rusza później (powrót sieci albo spóźnione załadowanie skryptu). */
const RECAPTCHA_URL = 'https://www.google.com/recaptcha/enterprise.js';
const APPCHK_TOKEN_MS = 4000;
const APPCHK = {mod:null, app:null, on:false, loading:false};
function acLoadScript(ms){
  if (navigator.onLine === false) return Promise.resolve(false);   // tryb samolotowy: skrypt mógłby być jeszcze w pamięci przeglądarki, ale ramka reCAPTCHA się nie pobierze
  if (self.grecaptcha && self.grecaptcha.enterprise) return Promise.resolve(true);
  if (APPCHK.loading) return Promise.resolve(false);   // poprzednia próba jeszcze trwa; jej onload uruchomi App Check
  return new Promise(res => {
    const s = document.createElement('script'); let t = null, fin = false;
    const done = ok => { if (fin) return; fin = true; clearTimeout(t); res(ok); };
    APPCHK.loading = true;
    s.src = RECAPTCHA_URL; s.async = true;
    s.onload = () => { APPCHK.loading = false; done(true); if (!APPCHK.on) acStart(); };   // po limicie czasu też: spóźniony skrypt uruchamia App Check
    s.onerror = () => { APPCHK.loading = false; s.remove(); done(false); };
    t = setTimeout(() => done(false), ms);
    document.head.appendChild(s);
  });
}
async function acStart(){
  if (APPCHK.on || !APPCHK.mod || !APPCHK.app) return APPCHK.on;
  if (!(await acLoadScript(2500)) || APPCHK.on) return APPCHK.on;
  try {
    // Limit czasu na token: gdy skrypt reCAPTCHA jest (z pamięci przeglądarki), ale jego ramka się nie pobierze (sieć padła, Wi-Fi bez internetu), execute() wisi bez końca.
    // Po limicie SDK zwraca błąd tokenu i logowanie oraz baza idą dalej bez niego (wymuszanie jest wyłączone).
    class TimedProvider extends APPCHK.mod.ReCaptchaEnterpriseProvider {
      getToken(){ return Promise.race([super.getToken(), new Promise((_, no) => setTimeout(() => no(new Error('App Check: limit czasu')), APPCHK_TOKEN_MS))]); }
    }
    APPCHK.mod.initializeAppCheck(APPCHK.app, {provider:new TimedProvider(APPCHECK_SITE_KEY), isTokenAutoRefreshEnabled:true}); APPCHK.on = true;
  } catch {}
  return APPCHK.on;
}
addEventListener('online', () => { if (!APPCHK.on) acStart(); });
async function initFirebase(){
  const v = '10.14.1', base = `https://www.gstatic.com/firebasejs/${v}/`;
  // App Check (A7) jest dodatkiem: brak modułu (np. start offline u kogoś, kto jeszcze go nie pobrał) nie może zatrzymać aplikacji.
  const [appMod, fs, au, ac] = await Promise.all([import(base + 'firebase-app.js'), import(base + 'firebase-firestore.js'), import(base + 'firebase-auth.js'),
    import(base + 'firebase-app-check.js').catch(() => null)]);
  const app = appMod.initializeApp(FIREBASE_CONFIG);
  // App Check musi ruszyć zaraz po utworzeniu aplikacji, przed pierwszym użyciem logowania i bazy – ale tylko, gdy da się pobrać skrypt reCAPTCHA (acStart).
  APPCHK.mod = ac; APPCHK.app = app;
  if (ac) await acStart();
  // Anonimowe konto urządzenia: baza wpuszcza do folderu tylko urządzenia, które podały jego PIN.
  const auth = au.getAuth(app);
  FB.uid = await new Promise(res => { const off = au.onAuthStateChanged(auth, u => { off(); res(u ? u.uid : null); }); });
  if (!FB.uid){ try { FB.uid = (await au.signInAnonymously(auth)).user.uid; } catch { FB.uid = null; } }
  let db;
  try { db = fs.initializeFirestore(app, {localCache:fs.persistentLocalCache({tabManager:fs.persistentMultipleTabManager()})}); }
  catch { db = fs.getFirestore(app); }
  Object.assign(FB, fs, {db});
}
function watchFolders(){
  FB.onSnapshot(FB.collection(FB.db, 'folders'), snap => {
    FOLDERS = snap.docs.map(d => ({id:d.id, ...d.data()})).sort((a, b) => String(a.name).localeCompare(String(b.name), 'pl'));
    if (!snap.metadata.fromCache || FOLDERS.length) store.foldersReady = true;
    let redraw = !FOLDER;   // D8 (E6-07): po wejściu na konto lista kont nie jest widoczna, więc jej zmiana nie przerysowuje widoku (nie zabiera fokusu z pola)
    if (FOLDER){
      const f = FOLDERS.find(x => x.id === FOLDER.id);
      if (f && f.name !== FOLDER.name){ FOLDER = {id:f.id, name:f.name}; LS.set('dz.folder', FOLDER); redraw = true; }
      // PIN zmieniony na innym urządzeniu (inna generacja dostępu): wyloguj i poproś o nowy PIN. Własna zmiana PIN-u (pinBusy) nie wylogowuje.
      const ag = f ? accGen(f.id) : null;
      // Wylogowanie tylko, gdy generacja z bazy jest wyższa od zapisanej albo migawka pochodzi z serwera (starsza kopia z pamięci podręcznej nie wylogowuje).
      const fg = f ? (f.gen || 0) : 0;
      if (f && ag !== null && fg > ag && LS.get(`dz.pinPend.${f.id}`, 0) === fg){ LS.set(accKey(f.id), accVal(fg)); LS.del(`dz.pinPend.${f.id}`); }   // własna zmiana PIN-u, która doszła po przerwie
      else if (f && !store.pinBusy && !store.creating && ag !== null && (fg > ag || (!snap.metadata.fromCache && ag !== fg))){ const nf = {id:f.id, name:f.name}; closeFolder(); LS.del(accKey(nf.id)); render(); askPin(nf, false, {changed:true}); return; }
      if (!f && !snap.metadata.fromCache && !snap.metadata.hasPendingWrites && !store.creating){ const gone = FOLDER.id; closeFolder(); accPurge(gone, true); delPendClear(gone); toast('To konto zostało usunięte.'); redraw = true; }
    }
    if (!snap.metadata.fromCache && !snap.metadata.hasPendingWrites && store.foldersReady && !store.creating && !store.pinBusy) accGone();   // E1-14: konta usunięte gdzie indziej znikają też stąd
    if (redraw) render();
    if (topSheet() && (topSheet().type === 'folders' || (topSheet().type === 'pin' && !topSheet().busy && pinMode(topSheet()) !== topSheet().shown))) renderSheet();
  }, () => { store.fireError = true; render(); });
}
function closeFolder(){
  if (unsubState) unsubState(); if (unsubSess) unsubSess(); if (unsubActive) unsubActive(); unsubState = unsubSess = unsubActive = null;
  dietClose();
  FOLDER = null; LS.del('dz.folder'); S = blankState(); SESS = []; ui.planId = null; ui.histN = 0; shareKnown = null; shareSent.clear(); bkHideReminder();
}
function openFolder(f){
  if (FOLDER && FOLDER.id !== f.id) dietClose();   // przełączenie konta: czekające zmiany diety idą jeszcze do starego (E4-12)
  if (unsubState) unsubState(); if (unsubSess) unsubSess();
  FOLDER = {id:f.id, name:f.name}; LS.set('dz.folder', FOLDER); LS.set(`dz.f.${f.id}.seen`, Date.now());
  S = normalize(LS.get(ZP.stateKey(f.id), null)); SESS = sortSess(LS.get(lsKey('sessions'), []));   // stan konta: ten sam klucz, do którego pisze ZP.store
  Z = ZP.fixZ(LS.get(zKey(f.id), null)); zLast = ZP.snap(S); zRetryN = 0; zWarned = false; zMirrorAt = 0; zHoldWarned = false; zSizeWarned = false; clearTimeout(zRetryT); clearTimeout(zRenderT);
  store.ready = false; store.dirty = false; ui.planId = null; ui.openItem = null; shareKnown = null; shareSent.clear();
  const fid = f.id;
  dietOpen(fid);
  unsubState = FB.onSnapshot(FB.doc(FB.db, 'folders', fid, 'data', 'state'), snap => {
    if (!FOLDER || FOLDER.id !== fid) return;
    if (!snap.exists()){
      if (!snap.metadata.fromCache){ store.ready = true; shareSeen(); render(); maybeMoveLocalData(); if (!ZP.emptyQ(Z.q)) flushFire(); }
      return;
    }
    const first = !store.ready; store.ready = true;
    // scalamy z niewysłanymi zmianami lokalnymi (kolejka Z); niczego nie pomijamy ani nie nadpisujemy w całości (E1-09)
    const doc = snap.data(), lay = ZP.layout(doc), hold = ZP.holdDoc(doc), qBefore = JSON.parse(JSON.stringify(Z.q));
    if (lay === 'v3') Z.q.f = 0;   // dokument jest już w układzie v3 (naprawił go ktoś inny albo my)
    let R;
    if (lay === 'v3'){ R = ZP.remoteV3(doc, p => normalize({plans:[p]}).plans[0] || p); Z.kn.v3 = true; ZP.rememberTombs(Z.kn, doc, Date.now()); }
    else if (hold) R = ZP.remoteHold();   // nieznany kształt (bez plans i pm): to nie jest pusty dokument – lokalne plany zostają, migracja czeka na kolejny odczyt
    else R = ZP.remoteOld(normalize(doc), Z.kn.v3, {pt:Z.kn.pt, ct:Z.kn.ct});
    const mg = ZP.merge(S, Z.q, Z.kn, R, Date.now());
    Z.q = mg.q; Z.kn = mg.kn;
    const inc = normalize(mg.S), changed = !ZP.same(inc, S);
    if (changed) S = inc;
    zLast = ZP.snap(S);
    if (!Object.keys(Z.q.p).length && !Object.keys(Z.q.pd).length) shareSeen();   // zmiany planów czekające na wysłanie zostają do syncShares
    if (lay === 'v3' && Date.now() - zMirrorAt > 30000 && ZP.checkMirror(doc, S, Z.q, Date.now())) zMirrorAt = Date.now();
    ZP.store(LS, fid, Z, Z, S, ZP.dropped(qBefore, Z.q));   // kolejka i stan: jedna funkcja zapisu, łączy się z drugą kartą; zdjęte przez scalenie wpisy schodzą też z zapisanej kolejki
    if (hold) zHoldToast(); else zHoldWarned = false;
    if (mg.notes.some(n => n.t === 'old-card-changed' || n.t === 'old-card-new')) toast('Starsza wersja strony zapisała dane na innym urządzeniu. Scalam je.');
    else if (mg.notes.some(n => n.t === 'remote-later')) toast('Zmiana z drugiego urządzenia była nowsza i zastąpiła Twoją zmianę tego samego planu.');
    if (changed || first){ zRenderSoon(); }
    if (first && topSheet() && topSheet().type === 'shareImp') renderSheet();
    if (!hold && !ZP.emptyQ(Z.q)){ clearTimeout(store.t); store.t = setTimeout(flush, 100); }   // przy nieznanym kształcie czekamy na kolejny odczyt (transakcja i tak by go wstrzymała)
  }, err => {
    techErr('odczyt planów', err);
    if (err && err.code === 'permission-denied' && FOLDER && FOLDER.id === fid){
      const ag = accGen(fid), lf = FOLDERS.find(x => x.id === fid), changed = ag !== null && !!lf && ag !== (lf.gen || 0);
      LS.del(accKey(fid)); const f = FOLDER; closeFolder(); render(); askPin(f, false, {changed});
    } else toastErr('Nie udało się wczytać planów z konta.');
  });
  unsubSess = FB.onSnapshot(FB.query(FB.collection(FB.db, 'folders', fid, 'sessions'), FB.orderBy('date', 'desc'), FB.limit(SESS_LIMIT)), snap => {
    if (!FOLDER || FOLDER.id !== fid) return;
    if (snap.metadata.fromCache && snap.empty && SESS.length) return;
    // lista z bazy + treningi niewysłane (których baza jeszcze nie ma) – nieudany zapis nie znika z historii (E1-10)
    const remote = snap.docs.filter(d => d.id !== ACTIVE_DOC).map(d => ({...d.data(), id:d.id, pending:d.metadata.hasPendingWrites}));
    const before = sessUnsent(fid), m = ZP.mergeSessions(remote, SESS, before, snap.metadata.fromCache);
    if (JSON.stringify(m.unsent) !== JSON.stringify(before)) LS.set(sessKey(fid), m.unsent);
    const list = sortSess(m.list);
    if (JSON.stringify(list) !== JSON.stringify(SESS)){ SESS = list; LS.set(lsKey('sessions'), SESS); render(); }
    if (m.resend.length) sessResend(fid, m.resend);
  }, e => techErr('odczyt treningów', e));
  watchActive(fid);
  render();
  if (SHARE_PENDING){ const c = SHARE_PENDING; SHARE_PENDING = null; setTimeout(() => openShareImport(c, true), 300); }
  else setTimeout(a2hsMaybe, 800);
  bkRemindSoon();
}
/* Podpowiedź o ekranie początkowym: tylko iPhone, tylko w karcie Safari (nie z ikony), po wejściu na konto, najwyżej raz na 30 dni. */
const A2HS_DAYS = 30;
function a2hsMaybe(){
  try {
    const box = $('#a2hs'); if (!box || !box.hidden) return;
    if (!/iPhone/.test(navigator.userAgent)) return;
    if (navigator.standalone === true || matchMedia('(display-mode: standalone)').matches) return;
    const last = LS.get('dz.a2hs', 0);
    if (last && Date.now() - last < A2HS_DAYS * 864e5) return;
    LS.set('dz.a2hs', Date.now()); box.hidden = false;
  } catch {}
}
/* ---------- udostępnianie planów kodem: shares/{KOD} ----------
   Kod powstaje dopiero po „Udostępnij” i zostaje przy planie (p.share). Dokument trzyma kopię planu i użyte w nim własne
   ćwiczenia; aktualizuje się po każdej zmianie planu (syncShares w flush), znika po „Przestań udostępniać”, usunięciu planu
   albo konta. Odczyt: każdy, kto zna dokładny kod (bez listy kodów). Zapis: tylko urządzenia z dostępem do konta (reguły). */
const SHARE_ABC = '23456789ABCDEFGHJKMNPQRSTUVWXYZ';   // bez 0/O, 1/I/L – łatwo przepisać
const SHARE_RE = /^[2-9A-HJKMNP-Z]{6}$/;
const shareFmt = c => c.slice(0, 3) + '-' + c.slice(3);
const shareClean = s => String(s || '').toUpperCase().replace(/[^0-9A-Z]/g, '');
const shareLink = c => location.origin + location.pathname + '?plan=' + c;
function shareNewCode(){ return [...crypto.getRandomValues(new Uint8Array(6))].map(x => SHARE_ABC[x % SHARE_ABC.length]).join(''); }
let SHARE_PENDING = null, shareBusy = false, shareKnown = null, SHARE_OPENED = false;
const shareSent = new Map();   // kod → treść ostatnio wysłana do bazy
// E6-15: kod z linku ?plan= zdejmujemy z adresu, ale trzymamy w sessionStorage (ta karta) do chwili użycia albo zamknięcia arkusza „Plan z kodu” –
// odświeżenie strony przed podaniem PIN-u go nie gubi. Zwykła zmienna zostaje na wypadek, gdyby sessionStorage było zablokowane.
const SHARE_SS = 'dz.sharePending';
const shareStash = c => { try { if (c) sessionStorage.setItem(SHARE_SS, c); else sessionStorage.removeItem(SHARE_SS); } catch {} };
try {
  const q = new URLSearchParams(location.search).get('plan');
  if (q){ SHARE_PENDING = shareClean(q); shareStash(SHARE_PENDING); history.replaceState(null, '', location.pathname + location.hash); }
  else { let v = null; try { v = sessionStorage.getItem(SHARE_SS); } catch {} if (v) SHARE_PENDING = shareClean(v); }
} catch {}
function shareStashSync(){   // arkusz „Plan z kodu” otwarty z linku zniknął (zamknięty, dodany plan, inny arkusz) → kod do niczego już niepotrzebny
  if (SHARE_OPENED && !sheets.some(x => x.type === 'shareImp')){ SHARE_OPENED = false; shareStash(null); }
}
function sharePayload(p){
  const items = p.items.map(({id, ...it}) => it);
  const ids = new Set(items.map(i => i.exId));
  return clone({fid:FOLDER.id, from:FOLDER.name, plan:{name:p.name || '', items}, custom:S.custom.filter(c => ids.has(c.id)), updatedAt:Date.now()});
}
const shareKey = d => JSON.stringify([d.from, d.plan, d.custom]);
function shareSeen(){   // stan przyszedł z bazy – kody w nim są już zsynchronizowane
  if (!FOLDER) return;
  shareKnown = new Set();
  for (const p of S.plans) if (p.share){ shareKnown.add(p.share); shareSent.set(p.share, shareKey(sharePayload(p))); }
}
function syncShares(){
  if (!fireOn() || !store.ready) return;
  const now = new Set();
  for (const p of S.plans){
    if (!p.share || now.has(p.share)) continue;
    now.add(p.share);
    const d = sharePayload(p), k = shareKey(d);
    if (shareSent.get(p.share) === k) continue;
    shareSent.set(p.share, k);
    FB.setDoc(FB.doc(FB.db, 'shares', p.share), d).catch(() => shareSent.delete(p.share));
  }
  for (const c of shareKnown || []) if (!now.has(c)){ shareSent.delete(c); FB.deleteDoc(FB.doc(FB.db, 'shares', c)).catch(() => {}); }
  shareKnown = now;
}
// dane z cudzego kodu – nie ufamy im: tylko znane pola, rozsądne długości i limity.
// kgAt (B4) celowo nie przechodzi: ciężar autora wygrywałby z historią odbiorcy; bez kgAt odbiorca z historią startuje ze swoich ciężarów, bez historii – z planu.
function shareSanitize(d){
  if (!d || typeof d !== 'object' || !d.plan || !Array.isArray(d.plan.items)) return null;
  const str = (v, n) => String(v ?? '').slice(0, n);
  const num = (v, a, b, def) => Number.isFinite(+v) && v !== null && v !== '' ? Math.min(b, Math.max(a, +v)) : def;
  const strs = v => Array.isArray(v) ? v.slice(0, 30).map(x => str(x, 300)) : [];
  const seenC = new Set();   // E2-15: dwa ćwiczenia o tym samym id w kodzie – bierzemy pierwsze
  const custom = (Array.isArray(d.custom) ? d.custom : []).filter(c => c && typeof c.id === 'string' && /^c_[a-z0-9]{1,30}$/.test(c.id) && !seenC.has(c.id) && seenC.add(c.id)).slice(0, 60).map(c => ({
    id:c.id, name:str(c.name, 80) || 'Ćwiczenie', group:str(c.group, 40), equipment:str(c.equipment, 40), mode:c.mode === 'time' ? 'time' : 'reps',
    steps:strs(c.steps), tips:strs(c.tips), primary:strs(c.primary), secondary:strs(c.secondary), custom:true, level:str(c.level, 20)}));
  const cids = new Set(custom.map(c => c.id));
  const known = id => EXMAP.has(id) || cids.has(id);   // E2-15: ćwiczenie z bazy albo własne dołączone do kodu (własne odbiorcy się nie liczą)
  const items = d.plan.items.filter(it => it && typeof it.exId === 'string').slice(0, 60).map(it => ({
    exId:str(it.exId, 120), mode:it.mode === 'time' ? 'time' : 'reps',
    rest:num(it.rest, 0, LIM.sec, S.settings.restSet), restAfter:num(it.restAfter, 0, LIM.sec, S.settings.restEx), note:str(it.note, 500), ssNext:!!it.ssNext,
    sets:clampSets((Array.isArray(it.sets) ? it.sets : []).slice(0, MAX_SETS).filter(t => t && typeof t === 'object')
      .map(t => it.mode === 'time' ? {sec:num(t.sec, 0, LIM.sec, 30), kg:num(t.kg, 0, LIM.kg, null), ...warmFlag(t)}
        : {reps:num(t.reps, 0, LIM.reps, 10), kg:num(t.kg, 0, LIM.kg, null), ...(num(t.bReps, 0, LIM.reps, null) != null ? {bReps:num(t.bReps, 0, LIM.reps, null)} : {}), ...warmFlag(t)}))}));
  // E2-15: pozycja bez serii albo z nieznanym ćwiczeniem nie trafia do planu (była „Usunięte ćwiczenie” z kartą „0 z 0”); superseria zamyka się wokół pominiętej
  const kept = [];
  for (const it of items){
    if (!it.sets.length || !known(it.exId)){ const l = kept[kept.length - 1]; if (l && l.ssNext) l.ssNext = it.ssNext; continue; }
    kept.push(it);
  }
  if (!kept.length) return null;
  if (kept[kept.length - 1].ssNext) kept[kept.length - 1].ssNext = false;
  return {from:str(d.from, 40), name:str(d.plan.name, 60), items:kept, custom, skipped:d.plan.items.length - kept.length};
}
// E2-15: własne ćwiczenia z kodu wobec własnych odbiorcy. To samo id i ta sama treść → to samo ćwiczenie (bez powielania); to samo id, ale inna treść → nowe id
// (chyba że odbiorca ma już identyczną kopię pod innym id); brak id u odbiorcy → bez zmian. Zwraca ćwiczenia do dopisania i mapę id → id w planie.
const shareExKey = c => JSON.stringify([String(c.name ?? ''), String(c.group ?? ''), String(c.equipment ?? ''), c.mode === 'time' ? 'time' : 'reps', c.steps || [], c.tips || [], c.primary || [], c.secondary || [], String(c.level ?? '')]);
function shareCustomPlan(d){
  const add = [], map = new Map();
  for (const c of d.custom){
    const same = S.custom.find(x => x.id === c.id);
    if (!same){ add.push(c); continue; }
    if (shareExKey(same) === shareExKey(c)) continue;
    const twin = S.custom.find(x => shareExKey(x) === shareExKey(c)) || add.find(x => shareExKey(x) === shareExKey(c) && x.id !== c.id);
    if (twin){ map.set(c.id, twin.id); continue; }
    let id; do id = 'c_' + uid(); while (S.custom.some(x => x.id === id) || add.some(x => x.id === id) || d.custom.some(x => x.id === id));
    map.set(c.id, id); add.push({...c, id});
  }
  return {add, map};
}
function shareExName(d, id){
  const c = d.custom.find(x => x.id === id) || S.custom.find(x => x.id === id);
  return c ? c.name : EXMAP.has(id) ? getEx(id).name : 'Nieznane ćwiczenie';
}
function openShareImport(code, fromLink){
  clearSheets(); openSheet({type:'shareImp', code:code || '', err:'', busy:false, d:null});
  SHARE_OPENED = !!code && fromLink;
  if (code) ACT.shareFind(); else $('#shcode')?.focus();   // od razu, w obsłudze stuknięcia: z opóźnieniem iPhone nie otwiera klawiatury (D8, E5-07)
}
/* ---------- PIN folderu ----------
   folders/{id}.pin = true, gdy folder ma PIN; skrót PIN-u w folders/{id}/secret/pin (nikt go nie odczyta).
   Urządzenie dostaje dostęp, zapisując folders/{id}/members/{uid} z tym samym skrótem – reguły bazy porównują go z sekretem.
   Bramka prób: folders/{id}/secret/gate (liczniki i czasy okien, bez skrótów). Każda próba PIN-u to transakcja pinTry: zwiększa bramkę
   i zapisuje „żeton” folders/{id}/tries/{uid} (skrót + czas serwera). Wpis members przechodzi tylko ze świeżym (≤ 15 min) żetonem
   o tym samym skrócie (pinCheck). Limit: 5 prób w 15 min i 10 w ciągu doby (stałe okna liczone po stronie bazy).
   Generacja dostępu: folders/{id}.gen i members/{uid}.gen (brak = 0). Zmiana PIN-u (ACT.pinChange) podnosi gen o 1
   i wylogowuje wszystkie inne urządzenia. GATE_* zmieniać razem z regułami (firestore.rules, funkcje gate*).
   Tryb „stare reguły”: gdy odczyt bramki zostanie odrzucony, aplikacja działa jak przed A3 (sam zapis wpisu members).
   Reset zapomnianego PIN-u (tylko konsola Firebase, konsola omija reguły):
    1) w konsoli przeglądarki policz skrót nowego PIN-u:
       crypto.subtle.digest('SHA-256', new TextEncoder().encode('dziennik-silowni:ID_KONTA:1234')).then(b => console.log([...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('')))
    2) wpisz wynik w folders/{id}/secret/pin → pole hash;
    3) jeśli PIN mógł wyciec – zwiększ pole gen w folders/{id} o 1 (typ number; brak pola = 0, więc wpisz 1) – to wyloguje wszystkie urządzenia;
    4) jeśli konto jest zablokowane limitem – usuń dokument folders/{id}/secret/gate. */
const GATE_15 = 5, GATE_DAY = 10, GATE_15_MS = 15 * 60e3, GATE_DAY_MS = 864e5;   // zmieniać razem z regułami
const accKey = fid => `dz.acc.${fid}`;
/* ---------- porządek w pamięci przeglądarki: dane kont (E6-05, E1-14) ----------
   Czyścimy tylko pamięć TEJ przeglądarki, nigdy bazy. Konto nieotwierane tu od ACC_STALE_DAYS dni traci lokalne dane (kopia jest w bazie), chyba że czekają w nim
   niewysłane zmiany. Konto usunięte w bazie (na tym albo innym urządzeniu) traci lokalne dane od razu, gdy serwer potwierdzi, że go nie ma (accGone).
   Przerwane usuwanie konta zostawia znacznik `dz.delPend` – kolejna próba dokończy to, czego brakowało (folderOpen, folderDeleteGo). */
const ACC_STALE_DAYS = 90;
const DELPEND = 'dz.delPend';
const delRunning = new Set();   // konta, których usuwanie trwa w tej chwili (nie „przerwane”)
const delStuck = id => !!delPendAll()[id] && !delRunning.has(id);
const delPendAll = () => { const v = LS.get(DELPEND, {}); return v && typeof v === 'object' && !Array.isArray(v) ? v : {}; };
const delPendSet = (id, o) => LS.set(DELPEND, {...delPendAll(), [id]:o});
function delPendClear(id){ const a = delPendAll(); if (id in a){ delete a[id]; if (Object.keys(a).length) LS.set(DELPEND, a); else LS.del(DELPEND); } }
function accLocalIds(dataOnly){   // dataOnly: tylko konta z danymi (dz.f.*), bez samego zapisu dostępu
  const ids = new Set(), re = dataOnly ? /^dz\.f\.([A-Za-z0-9_-]+)\./ : /^dz\.(?:f|acc|pinPend)\.([A-Za-z0-9_-]+)(?:\.|$)/;
  try { for (let i = 0; i < localStorage.length; i++){ const m = re.exec(localStorage.key(i) || ''); if (m) ids.add(m[1]); } } catch {}
  return ids;
}
function accPurge(fid, access){   // access: także zapis „to urządzenie zna PIN” (dla konta, którego już nie ma)
  const pre = `dz.f.${fid}.`, keys = [];
  try { for (let i = 0; i < localStorage.length; i++){ const k = localStorage.key(i); if (k && k.startsWith(pre)) keys.push(k); } } catch {}
  for (const k of [...keys, ...ZP.accountKeys(fid), `dz.pinPend.${fid}`, ...(access ? [accKey(fid)] : [])]) LS.del(k);
}
// → liczba kont, którym zdjęto lokalne dane; noWrite: wołane z LS.set przy pełnej pamięci, więc nic nie zapisujemy
function lsGc(noWrite){
  const now = Date.now(); let n = 0;
  for (const id of accLocalIds(true)){
    const seenK = `dz.f.${id}.seen`;
    if (FOLDER && FOLDER.id === id){ if (!noWrite) LS.set(seenK, now); continue; }
    const seen = LS.get(seenK, 0);
    if (!seen){ if (!noWrite) LS.set(seenK, now); continue; }   // pierwsze spotkanie z kontem po tej aktualizacji: 90 dni liczymy od teraz
    if (now - seen < ACC_STALE_DAYS * 864e5) continue;
    if (sessUnsent(id).length || !ZP.emptyQ(ZP.fixZ(LS.get(zKey(id), null)).q)) continue;   // niewysłane zmiany: zostają
    accPurge(id); n++;
  }
  return n;
}
let delStuckWarned = false;
// migawka listy kont z serwera: konta, których już nie ma, tracą lokalne dane; przerwane usuwanie przypomina o sobie raz
function accGone(){
  let n = 0;
  const pend = delPendAll();
  for (const id of new Set([...accLocalIds(), ...Object.keys(pend)])){
    if (FOLDERS.some(f => f.id === id) || (FOLDER && FOLDER.id === id) || delRunning.has(id)) continue;   // trwające usuwanie sprząta się samo
    accPurge(id, true); delPendClear(id); n++;
  }
  const stuck = Object.keys(pend).filter(id => !delRunning.has(id)).map(id => FOLDERS.find(f => f.id === id)).filter(Boolean);
  if (stuck.length && !delStuckWarned){ delStuckWarned = true; toast(`Usuwanie konta „${stuck[0].name}” nie zostało dokończone. Wybierz je na liście kont, żeby dokończyć.`, 7000); }
  return n;
}
// Generacja dostępu zapisana na tym urządzeniu: null = brak dostępu; stara wartość true = generacja 0.
const accGen = fid => { const v = LS.get(accKey(fid), false); return v === true ? 0 : (typeof v === 'number' && v > 0 ? v : null); };
const accVal = g => g > 0 ? g : true;
const gateRef = fid => FB.doc(FB.db, 'folders', fid, 'secret', 'gate');
const tryRef = fid => FB.doc(FB.db, 'folders', fid, 'tries', FB.uid);
async function pinHash(fid, pin){
  const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(`dziennik-silowni:${fid}:${pin}`));
  return [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
}
// Minuty do końca okna, które blokuje próby (0 = można próbować). Liczniki dotyczą okien, które trwają.
function gateWait(n15, w15, nd, wd, now){
  let wait = 0, blocked = false;
  if (nd >= GATE_DAY){ blocked = true; wait = wd + GATE_DAY_MS - now; }
  if (n15 >= GATE_15){ blocked = true; wait = Math.max(wait, w15 + GATE_15_MS - now); }
  return blocked ? Math.max(1, Math.ceil(wait / 60000)) : 0;
}
// g = {n15, w15, nd, wd} (czasy w ms) albo null (brak bramki). flip = {w15, wd}: odwraca decyzję „okno wygasło” (różnica zegarów na granicy).
function gateState(g, now, flip){
  const fresh15 = !g || (now > g.w15 + GATE_15_MS) !== !!(flip && flip.w15);
  const freshDay = !g || (now > g.wd + GATE_DAY_MS) !== !!(flip && flip.wd);
  const n15 = fresh15 ? 0 : g.n15, nd = freshDay ? 0 : g.nd;
  return {fresh15, freshDay, n15, nd, waitMin: g ? gateWait(n15, g.w15, nd, g.wd, now) : 0, left: Math.max(0, Math.min(GATE_15 - n15, GATE_DAY - nd))};
}
function waitText(min){
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60), m = min % 60;
  return `${h} godz.` + (m ? ` ${m} min` : '');
}
/* Jedna próba PIN-u: zwiększa bramkę i zapisuje żeton (transakcja, więc dwa urządzenia naraz nie przeskoczą limitu).
   → {ok, gen, left, waitMin} | {limit: minuty} | {legacy} (stare reguły) | {nopin} | {gone} | {net} */
async function pinTry(fid, hash){
  const gR = gateRef(fid), tR = tryRef(fid), fR = FB.doc(FB.db, 'folders', fid);
  const run = async flip => {
    const ctx = {read:false, hadGate:false, flip:null, fresh:false};
    try {
      return await withTimeout(FB.runTransaction(FB.db, async tx => {
        ctx.read = false;
        const gs = await tx.get(gR), fs = await tx.get(fR);
        ctx.read = true;
        if (!fs.exists()) return {gone:true};
        const gen = fs.data().gen || 0, gd = gs.exists() ? gs.data() : null;
        // Zegar telefonu nie może wskazywać czasu sprzed ostatniego zapisu serwera (gate.at) – wtedy bierzemy ten czas (korekta zegara cofniętego).
        const lastAt = gd && gd.at && gd.at.toMillis ? gd.at.toMillis() : 0, now = Math.max(Date.now(), lastAt);
        const raw = gd ? {n15:gd.n15, w15:gd.w15.toMillis(), nd:gd.nd, wd:gd.wd.toMillis()} : null;
        ctx.hadGate = !!gd;
        if (raw) ctx.flip = {w15:Math.abs(now - (raw.w15 + GATE_15_MS)) < 12e4, wd:Math.abs(now - (raw.wd + GATE_DAY_MS)) < 12e4};
        const st = gateState(raw, now, flip);
        ctx.fresh = !!raw && (st.fresh15 || st.freshDay);   // aplikacja uznała, że okno wygasło – jeśli baza odrzuci zapis, to różnica zegarów
        if (st.waitMin) return {limit:st.waitMin};
        tx.set(gR, {n15:st.n15 + 1, w15:st.fresh15 ? FB.serverTimestamp() : gd.w15, nd:st.nd + 1, wd:st.freshDay ? FB.serverTimestamp() : gd.wd, at:FB.serverTimestamp()});
        tx.set(tR, {hash, at:FB.serverTimestamp()});
        const n15 = st.n15 + 1, nd = st.nd + 1;   // stan po tej próbie (okna, które zaczęły się teraz, mają początek = now)
        return {ok:true, gen, left:Math.max(0, Math.min(GATE_15 - n15, GATE_DAY - nd)), waitMin:gateWait(n15, st.fresh15 ? now : raw.w15, nd, st.freshDay ? now : raw.wd, now)};
      }));
    } catch (e){ return {fail:(e && e.code) || 'err', ctx}; }
  };
  let r = await run(null);
  if (r.fail === 'permission-denied' && !r.ctx.read) return {legacy:true};
  if (r.fail === 'permission-denied'){
    // Zapis odrzucony mimo udanego odczytu: brak sekretu (tworzenie bramki) albo różnica zegarów na granicy okna – jedno ponowienie.
    if (!r.ctx.hadGate) return {nopin:true};
    const fl = r.ctx.flip;
    if (fl && (fl.w15 || fl.wd)){ r = await run(fl); if (!r.fail) return r; }
    // Aplikacja uważała okno za wygasłe, a baza nie: zegar telefonu różni się od serwera o więcej niż ok. 2 min (nie prawdziwy limit).
    if (r.fail === 'permission-denied') return r.ctx.fresh ? {clock:true} : {limit:1};
    return {net:true};
  }
  return r.fail ? {net:true} : r;
}
/* Próba + wejście na konto (wpis members). → {ok, gen, compat?} | {bad, left, waitMin} | {limit} | {clock} | {nopin} | {gone} | {net} | {legacy, ok|bad} */
async function pinCheck(fid, hash){
  const t = await pinTry(fid, hash);
  const mRef = FB.doc(FB.db, 'folders', fid, 'members', FB.uid);
  if (t.legacy){
    try { await withTimeout(FB.setDoc(mRef, {hash, at:Date.now()})); return {legacy:true, ok:true, gen:0}; }
    catch (e){ return e && e.code === 'permission-denied' ? {legacy:true, bad:true} : {net:true}; }
  }
  if (!t.ok) return t;
  try { await withTimeout(FB.setDoc(mRef, {hash, at:Date.now(), ...(t.gen ? {gen:t.gen} : {})})); return {ok:true, gen:t.gen}; }
  catch (e){
    if (!(e && e.code === 'permission-denied')) return {net:true};
    // Konto ze zmienionym PIN-em (gen > 0) po wycofaniu reguł: stare isMember nie zna pola gen i odrzuca wpis. Jedna próba bez gen (tryb zgodności).
    if (t.gen){
      try { await withTimeout(FB.setDoc(mRef, {hash, at:Date.now()})); return {ok:true, gen:t.gen, compat:true}; }
      catch (e2){ if (!(e2 && e2.code === 'permission-denied')) return {net:true}; }
    }
    return {bad:true, left:t.left, waitMin:t.waitMin};
  }
}
function pinMode(s){
  if (s.del) return 'del';
  if (s.change) return 'change';
  if (s.isNew) return 'new';
  if (s.setOwn) return 'set';
  const f = FOLDERS.find(x => x.id === s.id);
  if (f) return f.pin ? 'enter' : 'nopin';
  return store.foldersReady ? 'gone' : 'wait';
}
function askPin(f, isNew=false, opt={}){
  clearSheets(); openSheet({type:'pin', id:f.id, name:f.name, isNew, changed:!!opt.changed, err:'', busy:false});
  $('#pin1')?.focus();   // jak wyżej: od razu
}
async function requestFolder(f, skipCheck=false){
  const lf = FOLDERS.find(x => x.id === f.id) || f, gen = lf.gen || 0, ag = accGen(f.id);
  if (!skipCheck && ag !== null && ag === gen){ openFolder(f); return; }
  if (!skipCheck && FB.uid){
    // D8 (E5-07): okno PIN-u otwieramy od razu, w obsłudze stuknięcia (fokus w askPin) – iPhone otwiera klawiaturę tylko wtedy, a niżej czekamy na odpowiedź bazy.
    // Po odpowiedzi tylko dopasowujemy okno: dostęp już jest = zamykamy je i wchodzimy; PIN zmieniony na innym urządzeniu = napis o zmianie.
    askPin(f);
    const mine = () => { const s = topSheet(); return s && s.type === 'pin' && s.id === f.id && !s.busy && !s.isNew && !s.change && !s.setOwn && !s.del ? s : null; };
    try {
      const m = await FB.getDoc(FB.doc(FB.db, 'folders', f.id, 'members', FB.uid));
      const s = mine(); if (!s) return;   // okno zamknięte albo zajęte czym innym: nie przeszkadzamy
      if (m.exists()){
        if ((m.data().gen || 0) === gen){ LS.set(accKey(f.id), accVal(gen)); clearSheets(); renderSheet(); openFolder(f); return; }
        s.changed = true; const wpis = $('#pin1'); if (!wpis || !wpis.value){ renderSheet(); $('#pin1')?.focus(); }   // PIN zmieniony na innym urządzeniu
      }
    } catch {}
    return;
  }
  askPin(f);
}
const withTimeout = (p, ms=12000) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej({code:'timeout'}), ms))]);
function maybeMoveLocalData(){
  if (LS.get('dz.movedLocal', false) || hasData(S) || SESS.length) return;
  const st = normalize(LS.get('dz.state', null)), ss = LS.get('dz.sessions', []) || [];
  if (!st.plans.length && !st.custom.length && !ss.length) return;
  confirmBox('Przenieść wcześniejsze dane?', `Na tym urządzeniu są plany i treningi zapisane przed wprowadzeniem kont (${st.plans.length} ${pl(st.plans.length,'plan','plany','planów')}, ${ss.length} ${pl(ss.length,'trening','treningi','treningów')}). Przenieść je do konta „${FOLDER.name}”?`, 'Przenieś', () => {
    LS.set('dz.movedLocal', true);
    S = st; persist(); sortSess(ss).forEach(x => saveSession(x)); render(); toast('Przeniesiono dane do konta.');
  }, false);
}
function vFolders(){
  let h = `<p style="margin:0;color:var(--ink-2)">Wybierz swoje konto. Plany i historia każdej osoby zapisują się osobno w internecie, więc nic nie zniknie po zamknięciu strony i otworzysz je na każdym urządzeniu.</p>`;
  if (!store.foldersReady) h += `<div class="card muted">${store.fireError ? 'Nie udało się wczytać kont. Sprawdź połączenie z internetem.' : 'Wczytuję konta…'}</div>`;
  else h += `<section class="plan">${FOLDERS.map(f => `<button class="dayrow plan-link" data-act="folderOpen" data-id="${esc(f.id)}"><div class="dn">${esc(f.name)}${delStuck(f.id) ? ' <span class="muted small">· usuwanie przerwane</span>' : ''}</div>${svg('chev','i s chev')}</button>`).join('') || '<div class="dayrow"><span class="muted">Nie ma jeszcze żadnych kont. Dodaj pierwsze poniżej.</span></div>'}</section>`;
  h += newFolderField();
  return `<div class="wrap stack">${h}</div>`;
}
const newFolderField = () => `<div class="field"><label class="lbl" for="newfolder">Nowa osoba</label><div class="row" style="flex-wrap:nowrap"><input class="input" id="newfolder" maxlength="40" placeholder="Imię, np. Olek" autocomplete="off"><button class="btn primary" data-act="folderCreate">Dodaj</button></div></div>`;
async function initStore(){
  if (FIRE){
    render();
    try { await initFirebase(); }
    catch { store.fireError = true; render(); return; }
    watchFolders(); setTimeout(lsGc, 4000);   // E6-05: konta nieotwierane od 90 dni tracą lokalne dane (po otwarciu bieżącego konta)
    // Folder z poprzedniej sesji: lista kont (z generacją) dopiero się wczytuje – otwieramy od razu, a watchFolders sprawdzi generację.
    if (FOLDER){ const f = FOLDER; if (accGen(f.id) !== null) openFolder(f); else { closeFolder(); render(); requestFolder(f); } }
    return;
  }
  let db = null, user = null;
  try { [db, user] = await Promise.all([window.claude?.use?.('db') ?? null, window.claude?.use?.('user') ?? null]); } catch {}
  let id = null;
  try { id = user ? await user.id() : null; } catch {}
  if (!db || !id){ store.mode = 'local'; store.ready = true; render(); bkRemindSoon(); return; }
  store.mode = 'cloud'; store.db = db; store.uid = id;
  store.ref = db.doc('data/users/' + id + '/state');
  store.col = store.ref.collection('sessions');
  const slow = setTimeout(() => { store.slow = true; render(); }, 10000);
  const settle = () => { clearTimeout(slow); store.slow = false; };
  store.ref.onSnapshot(snap => {
    if (!snap.metadata.fromCache) settle();
    if (!snap.exists){
      if (!snap.metadata.fromCache){
        if (!store.ready && hasData(S) && !LS.get('dz.migState', false)){ LS.set('dz.migState', true); store.dirty = true; flush(); }
        store.ready = true; render();
      }
      return;
    }
    const first = !store.ready; store.ready = true;
    if (store.dirty || store.writing){ return; }
    const inc = normalize(snap.data());
    if (JSON.stringify(inc) !== JSON.stringify(S)){ S = inc; LS.set('dz.state', S); render(); }
    else if (first) render();
  }, () => { settle(); store.mode = 'local'; store.ready = true; toastErr('Synchronizacja niedostępna. Dane zapisują się w tej przeglądarce.'); render(); });
  store.col.orderBy('date', 'desc').limit(SESS_LIMIT).onSnapshot(async snap => {
    if (snap.metadata.fromCache && snap.empty) return;
    const cloud = snap.docs.map(d => ({...d.data(), id:d.id}));
    if (!snap.metadata.fromCache && !LS.get('dz.migSess', false)){
      LS.set('dz.migSess', true);
      const ids = new Set(cloud.map(s => s.id));
      for (const s of SESS.filter(s => !ids.has(s.id))){ try { await store.col.doc(s.id).set(s); cloud.push(s); } catch {} }
    }
    cloud.sort((a, b) => String(b.date).localeCompare(String(a.date)));
    if (JSON.stringify(cloud) === JSON.stringify(SESS)) return;
    SESS = cloud; LS.set('dz.sessions', SESS);
    render();
  }, () => {});
  bkRemindSoon();
}

