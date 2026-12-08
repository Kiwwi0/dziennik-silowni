/* ---------- wspólna baza (foods/{ean}), Open Food Facts i skaner ---------- */
const SCAN_CACHE = new Map();    // ean → produkt (wspólna baza / Open Food Facts), żeby prodOf znalazł go przed dodaniem do „Moich”
const SHARED_NEW = new Map();    // id (= ean) → 'off'|'user': produkt, którego nie ma we wspólnej bazie; trafia tam przy pierwszym dodaniu do posiłku
const sharedCache = new Map();   // znormalizowane zapytanie → wyniki wyszukiwania we wspólnej bazie
const SH = {key:'', busy:false};
var SCAN = null, scanSeq = 0;    // var: renderSheet woła scanStop() zanim ten fragment się wykona
let sharedT = null, zxP = null;
const sharedOn = () => !!FB.db;
const ZX_URL = './lib/zxing-0.21.3.min.js';   // czytnik kodów z własnej strony (web/lib, plik z npm @zxing/library 0.21.3, licencja obok); numer wersji w nazwie
const SHARED_META = new Map();   // ean → {typed, confirmed, verified}: produkt wzięty ze wspólnej bazy; typed = wpisany ręcznie przez jedną osobę, confirmed = sprawdzony przez właściciela (vf) albo dawniej awansowany głosami, verified = vf
const OFF_ALT = new Map();       // ean → wartości z Open Food Facts różne od niepotwierdzonych we wspólnej bazie (karta „Użyj tych”, E4-02)
const OFF_PICKED = new Set();    // ean, dla którego wybrano „Użyj tych”: odczyt wspólnej bazy w tle nie nadpisuje już tych wartości
// Pola src z bazy nie przenosimy na produkt: może je wpisać każdy (E4-04). „off” dostaje tylko to, co pobrało z Open Food Facts to urządzenie.
function fromShared(ean, d){
  const p = cleanProd({id:ean, n:d.n, brand:d.brand, u:d.u, k:d.k, b:d.b, w:d.w, t:d.t, f:d.f, pg:d.pg, po:d.po, src:'scan', ean, fx:!!(d.fw || d.fn)});
  if (p) SHARED_META.set(p.id, {typed:d.src === 'user' && !d.fw && !d.vf, confirmed:!!(d.fw || d.vf), verified:!!d.vf});
  return p;
}
// kody nadawane w sklepie (towar na wagę, wypieki, marki własne): ten sam kod gdzie indziej to inny towar, więc nie szukamy go i nie zapisujemy we wspólnej bazie (E4-05)
const storeEan = ean => /^(2\d{12}|[02]\d{7})$/.test(ean || '');
// opis pochodzenia produktu w oknie ilości i w formularzu
function srcLabel(p){
  if (!p) return '';
  const fx = p.fx ? ', poprawione przez użytkowników' : '';
  if (p.off) return 'Dane: Open Food Facts (ODbL)' + fx;
  const m = inMine(p.id) ? null : SHARED_META.get(p.id);
  if (m && m.verified) return 'Wspólna baza – sprawdzone';
  if (m && m.typed) return 'Wspólna baza – dodane przez użytkownika, niepotwierdzone';
  return m || p.fx ? 'Wspólna baza' + fx : '';
}
// E4-02 (źródła danych): przy produkcie pobranym z Open Food Facts napis z odnośnikiem do jego strony (tylko gdy kod to same cyfry)
const OFF_BASE = 'Dane: Open Food Facts (ODbL)';
function srcHTML(p){
  const t = srcLabel(p);
  if (!t || !p.off || !t.startsWith(OFF_BASE) || !/^\d{8,14}$/.test(p.ean || '')) return esc(t);
  return `<a class="src-a" href="https://world.openfoodfacts.org/product/${p.ean}" target="_blank" rel="noopener noreferrer">${OFF_BASE}</a>${esc(t.slice(OFF_BASE.length))}`;
}
// dane z Open Food Facts, które się nie sumują, czekają ze wspólną bazą na zapisanie formularza produktu (E4-01)
const sharedHeld = p => !!p && SHARED_NEW.get(p.id) === 'off' && sumWarn(p);
const phraseKey = q => norm(q || '').split(/\s+/).filter(Boolean).join(' ');
async function sharedGet(ean){   // produkt | false (na pewno go nie ma) | null (nie wiadomo – brak sieci/uprawnień)
  if (!sharedOn()) return null;
  try { const snap = await FB.getDoc(FB.doc(FB.db, 'foods', ean)); return snap.exists() ? (fromShared(ean, snap.data() || {}) || false) : false; }
  catch { return null; }
}
// C5: do wspólnej bazy pisze tylko urządzenie z kontem – reguły sprawdzają wpis users/{uid} = {fid}. Wysyłany dopiero przed zapisem
// do wspólnej bazy; logowania i PIN-u nie dotyka. → obietnica zapisu albo null (brak konta: nic nie piszemy).
const USER_KEY = 'dz.userFid';
let userWrite = {key:'', p:null};
function sharedUser(){
  if (!sharedOn() || !FB.uid || !FOLDER) return null;
  const key = FB.uid + ':' + FOLDER.id;
  if (LS.get(USER_KEY, '') === key) return Promise.resolve();
  if (userWrite.key !== key){
    const p = FB.setDoc(FB.doc(FB.db, 'users', FB.uid), {fid:FOLDER.id}).then(() => { LS.set(USER_KEY, key); });
    userWrite = {key, p};
    const done = () => { if (userWrite.p === p) userWrite = {key:'', p:null}; };
    p.then(done, done);
  }
  return userWrite.p;
}
// słowa nazwy i marki do wyszukiwania po słowie (E4-15): najpierw całe słowa, potem ich początki (2–15 znaków), najwyżej 100 pozycji
const WORD_MAX = 15, WORDS_MAX = 100;
const nameWords = x => norm(x || '').split(/[^a-z0-9]+/).filter(w => w.length >= 2);
function searchWords(n, brand){
  const words = nameWords((n || '') + ' ' + (brand || '')).map(w => w.slice(0, WORD_MAX)), out = new Set(words);
  for (let len = 2; len < WORD_MAX; len++) for (const w of words) if (w.length > len) out.add(w.slice(0, len));
  return [...out].slice(0, WORDS_MAX);
}
function sharedPut(p, src){   // tylko create – reguły nie pozwalają zmieniać ani usuwać; bez informacji, kto dodał
  if (!sharedOn() || !FB.uid || !FOLDER || !/^[0-9]{8,14}$/.test(p.ean || '') || storeEan(p.ean)) return;
  const d = {n:p.n, brand:p.brand || '', u:p.u, k:p.k, b:p.b, w:p.w, t:p.t, f:p.f || 0, pg:p.pg || null, po:p.po || '', q:phraseKey(p.n).slice(0, 80), src, at:Date.now()};
  const u = sharedUser(); if (u) u.catch(() => {});   // zapisy idą do bazy w tej kolejności, także te z kolejki offline
  const ref = FB.doc(FB.db, 'foods', p.ean), ok = () => sharedCache.clear();
  FB.setDoc(ref, {...d, s:searchWords(d.n, d.brand)}).then(ok, e => {
    // odmowa: baza może mieć jeszcze stare reguły (nie znają pola s) – jedna próba bez niego
    if (e && e.code === 'permission-denied') FB.setDoc(ref, d).then(ok).catch(() => {});
  });
}
// raz na urządzenie: produkty dodane przed C5 dostają słowa wyszukiwania (do 600 dokumentów, po 30)
const BACK_KEY = 'dz.sBack';
let backRun = null;
function sharedBackfill(){
  if (backRun || LS.get(BACK_KEY, false) || !sharedOn() || !FB.uid || !FOLDER || !FB.updateDoc || navigator.onLine === false) return backRun;
  backRun = (async () => {
    let done = 0, denied = 0, lost = 0, last = null;   // lost – odmowa inna niż z reguł (brak sieci, limit czasu): trzeba ponowić
    try {
      await withTimeout(sharedUser());
      for (let page = 0; page < 20; page++){
        const snap = await FB.getDocs(FB.query(FB.collection(FB.db, 'foods'), FB.orderBy('at'), ...(last ? [FB.startAfter(last)] : []), FB.limit(30)));
        if (snap.metadata.fromCache) return;
        for (const d of snap.docs){
          const x = d.data() || {}; if ('s' in x) continue;
          try { await withTimeout(FB.updateDoc(FB.doc(FB.db, 'foods', d.id), {s:searchWords(x.n, x.brand)})); done++; }
          catch (e){ if (e && e.code === 'permission-denied') denied++; else lost++;
            if (lost >= 3 || (denied >= 3 && !done)) return; }   // sieć albo stare reguły: spróbujemy przy następnym uruchomieniu
        }
        if (snap.docs.length < 30) break;
        last = snap.docs[snap.docs.length - 1];
      }
      if (done) sharedCache.clear();
      if (!lost && (done || !denied)) LS.set(BACK_KEY, true);
    } catch {}
  })();
  return backRun;
}
function sharedSearch(){   // po początku nazwy (`q`, cała fraza) i po słowie nazwy lub marki (`s`), z opóźnieniem po wpisywaniu
  clearTimeout(sharedT);
  const s = topSheet(); if (!s || s.type !== 'dietAdd') return;
  const key = phraseKey(s.q); SH.key = key; SH.busy = false;
  if (!sharedOn() || key.length < 2 || sharedCache.has(key)) return;
  SH.busy = true;
  sharedT = setTimeout(async () => {
    sharedBackfill();
    let list = null;
    const col = FB.collection(FB.db, 'foods'), word = nameWords(key).sort((a, b) => b.length - a.length)[0];
    const qs = [FB.query(col, FB.orderBy('q'), FB.startAt(key), FB.endAt(key + ''), FB.limit(30))];
    if (word && FB.where) qs.push(FB.query(col, FB.where('s', 'array-contains', word.slice(0, WORD_MAX)), FB.limit(30)));
    const got = (await Promise.allSettled(qs.map(async q => FB.getDocs(q)))).filter(r => r.status === 'fulfilled');
    if (got.length){
      const found = new Map();
      for (const r of got) for (const d of r.value.docs) if (!found.has(d.id) && !storeEan(d.id)) found.set(d.id, d.data() || {});
      // o tym, co się pokaże, decyduje faktyczna nazwa i marka (filtr w fillDietList), nie pole s z bazy
      list = [...found].map(([id, d]) => fromShared(id, d)).filter(Boolean);
    }
    if (list){ sharedCache.set(key, list); list.forEach(x => SCAN_CACHE.set(x.id, x)); }
    if (SH.key === key){ SH.busy = false; const t = topSheet(); if (t && t.type === 'dietAdd') fillDietList(); }
  }, 350);
}
/* ---------- zgłoszenia poprawek wspólnej bazy (C5) ---------- */
// Poprawka w „Edytuj produkt” działa od razu tylko u autora (kopia w „Moich produktach”). Do wspólnej bazy idzie jako zgłoszenie
// reports/{kod}_{w|n}_{konto} – „w” wartości odżywcze bez porcji, „n” nazwa z marką – i zmienia foods/{ean} dopiero po zatwierdzeniu
// przez konto właściciela (ekran „Zgłoszenia”, SHEETS.reports). Jedno zgłoszenie danego rodzaju z konta na produkt; ponowne nadpisuje.
const OWNER_FID = 'vt7bnb1nme6mtfywhsknme6m';   // konto „Admin” – zmieniać razem z ownerFid() w firestore.rules
const isOwnerAcc = () => !!FOLDER && FOLDER.id === OWNER_FID && sharedOn();
const FIXC = new Map();   // ean → {shared: dokument foods/{ean} | false, pending:{w, n}: moje zgłoszenie (dane) | null}
const FIX_KINDS = ['w', 'n'];
const FIX_LBL = {k:'kcal', b:'B', w:'W', t:'T', f:'błonnik', u:'jednostka'};
const FIX_VALS = ['u', 'k', 'b', 'w', 't', 'f'];
const fixRound = (v, d) => Math.round((+v || 0) * d) / d;
function fixVal(k, o){   // wartość pola po zaokrągleniu porównawczym: kcal do 1, makro do 0,1
  if (k === 'u') return o.u === 'ml' ? 'ml' : 'g';
  return fixRound(o[k], k === 'k' ? 1 : 10);
}
function fixCanon(kind, p){   // „czy to ta sama wersja” (nazwa bez wielkości liter i polskich znaków)
  if (kind === 'n') return phraseKey(p.n) + '|' + phraseKey(p.brand);
  return JSON.stringify(FIX_VALS.map(k => fixVal(k, p)));
}
const fixData = (kind, p) => kind === 'n' ? {n:String(p.n || '').trim().slice(0, 80), brand:String(p.brand || '').trim().slice(0, 60)}
  : {u:p.u === 'ml' ? 'ml' : 'g', k:fixRound(p.k, 1), b:fixRound(p.b, 10), w:fixRound(p.w, 10), t:fixRound(p.t, 10), f:fixRound(p.f, 10)};
const fixName = o => String(o.n || '') + (o.brand ? ' · ' + o.brand : '');
function fixDiff(a, b){   // różnice mojej kopii (a) ze wspólną bazą (b): [{kind, field, mine, shared}]; porcja jest osobista – nie liczy się
  const out = [];
  if (fixCanon('w', a) !== fixCanon('w', b))
    for (const k of ['k', 'b', 'w', 't', 'f', 'u']){ const x = fixVal(k, a), y = fixVal(k, b); if (x !== y) out.push({kind:'w', field:k, mine:x, shared:y}); }
  if (fixCanon('n', a) !== fixCanon('n', b)) out.push({kind:'n', field:'n', mine:fixName(a), shared:fixName(b)});
  return out;
}
const fixShow = (k, v) => v == null || v === '' ? '–' : k === 'u' ? String(v) : fmtN(v);
const fixLine = d => d.kind === 'n' ? `nazwa: „${d.mine}” · wspólna „${d.shared}”` : `${FIX_LBL[d.field]} ${fixShow(d.field, d.mine)} · wspólna ${fixShow(d.field, d.shared)}`;
const fixBrief = (kind, g) => kind === 'n' ? 'nazwa: „' + fixName(g) + '”' : `${fmtN(g.k)} kcal · B ${fmtN(g.b)} · W ${fmtN(g.w)} · T ${fmtN(g.t)} · błonnik ${fmtN(g.f)} (na 100 ${g.u})`;
const repId = (ean, kind, fid) => `${ean}_${kind}_${fid}`;
const userReady = () => !!(FB.uid && FOLDER) && LS.get(USER_KEY, '') === FB.uid + ':' + FOLDER.id;   // to urządzenie ma już wpis users/{uid}
async function fixLoad(ean, force){   // stan wspólnej bazy i moich zgłoszeń; null = nie wiadomo (brak sieci, brak logowania, tryb lokalny)
  if (!sharedOn() || !FB.uid || !/^[0-9]{8,14}$/.test(ean || '') || storeEan(ean)) return null;
  if (!force && FIXC.has(ean)) return FIXC.get(ean);
  let r = null;
  try {
    const sn = await FB.getDoc(FB.doc(FB.db, 'foods', ean));
    if (!sn.metadata.fromCache){   // odpowiedź z pamięci podręcznej (offline) nie mówi, jak jest naprawdę
      const pending = {w:null, n:null};
      if (FOLDER && userReady()){   // moje zgłoszenia czyta tylko urządzenie z kontem; odmowa = nie wiadomo, karta bez nich
        const rs = await Promise.allSettled(FIX_KINDS.map(k => FB.getDoc(FB.doc(FB.db, 'reports', repId(ean, k, FOLDER.id)))));
        rs.forEach((x, i) => { if (x.status === 'fulfilled' && x.value.exists()) pending[FIX_KINDS[i]] = x.value.data(); });
      }
      r = {shared:sn.exists() ? sn.data() : false, pending};
    }
  } catch {}
  if (r){ FIXC.set(ean, r); if (r.shared && SCAN_CACHE.has(ean) && !OFF_PICKED.has(ean)){ const old = SCAN_CACHE.get(ean), nw = fromShared(ean, r.shared); if (nw && old && old.pk > 0) nw.pk = old.pk; SCAN_CACHE.set(ean, nw); } }
  else FIXC.delete(ean);
  return r;
}
async function fixSend(ean, kind, p){   // → {st:'sent'|'err'}
  if (!sharedOn() || !FB.uid || !FOLDER) return {st:'err'};
  const ref = FB.doc(FB.db, 'reports', repId(ean, kind, FOLDER.id)), data = {ean, kind, ...fixData(kind, p), at:Date.now()};
  const send = async () => { await withTimeout(sharedUser()); await withTimeout(FB.setDoc(ref, data)); };
  try {
    try { await send(); }
    catch (e){ if (!(e && e.code === 'permission-denied')) throw e; LS.del(USER_KEY); await send(); }   // np. wpis users/{uid} zniknął z bazy
  } catch { return {st:'err'}; }
  return {st:'sent'};
}
function fixToast(res){
  if (!res.length) return;
  (res.some(r => r.st === 'err') ? toastErr : toast)(res.some(r => r.st === 'err') ? 'Nie udało się zgłosić poprawki. Spróbuj później.' : 'Zgłoszono – poprawka czeka na sprawdzenie.');
}
async function fixReport(ean, p, kinds){
  const res = []; for (const k of kinds) res.push(await fixSend(ean, k, p));
  fixToast(res); await fixLoad(ean, true); fixPaint();
}
// zgłaszamy tylko rodzaje, które różnią się od wspólnej bazy i nie czekają już w tej samej postaci
const fixTodo = (p, c) => [...new Set(fixDiff(p, c.shared).map(d => d.kind))].filter(k => !(c.pending[k] && fixCanon(k, c.pending[k]) === fixCanon(k, p)));
async function fixAuto(rec){   // po zapisie osobistej poprawki z zaznaczonym „Zgłoś poprawkę”
  const c = await fixLoad(rec.ean, true); if (!c || !c.shared) return;
  const kinds = fixTodo(rec, c); if (kinds.length) await fixReport(rec.ean, rec, kinds);
}
function fixCardHTML(s){
  const p = s.pid && prodOf(s.pid); if (!p || !/^[0-9]{8,14}$/.test(p.ean || '') || !sharedOn()) return '';
  const c = FIXC.get(p.ean); if (!c || !c.shared) return '';
  const diffs = inMine(p.id) ? fixDiff(p, c.shared) : [];
  let out = '';
  if (diffs.length){
    const rep = fixTodo(p, c).length && FOLDER;
    out += `<div class="card fixcard"><p class="fx-l">Wspólna baza</p><p class="fx-h">Twoje dane różnią się od wspólnej bazy</p>
      <div>${diffs.slice(0, 5).map(d => `<p class="fx-v num">${esc(fixLine(d))}</p>`).join('')}${diffs.length > 5 ? `<p class="fx-v">…i ${diffs.length - 5} więcej</p>` : ''}</div>
      <div class="row"><button class="btn sm" data-act="fixUse">Użyj wspólnych</button>${rep ? '<button class="btn sm" data-act="fixMine">Zgłoś moje</button>' : ''}</div></div>`;
  }
  for (const k of FIX_KINDS){
    const g = c.pending[k]; if (!g) continue;
    out += `<div class="card fixcard"><p class="fx-l">Wspólna baza</p><p class="fx-h">Twoja poprawka czeka na sprawdzenie</p><p class="fx-v num">${esc(fixBrief(k, g))}</p>
      <div class="row"><button class="btn sm" data-act="fixWithdraw" data-kind="${k}">Wycofaj</button></div></div>`;
  }
  return out;
}
// Ekran „Zgłoszenia” (tylko konto właściciela): lista do 50 zgłoszeń, najstarsze pierwsze, z obecnymi danymi produktu.
const REP = {busy:false, err:'', items:[]};
async function repLoad(){
  if (!isOwnerAcc()) return;
  REP.busy = true; REP.err = ''; renderSheet();
  try {
    await withTimeout(sharedUser());
    const qs = await withTimeout(FB.getDocs(FB.query(FB.collection(FB.db, 'reports'), FB.orderBy('at'), FB.limit(50))));
    const eans = [...new Set(qs.docs.map(d => d.data().ean))], foods = new Map();
    await Promise.all(eans.map(async e => { const f = await FB.getDoc(FB.doc(FB.db, 'foods', e)); foods.set(e, f.exists() ? f.data() : null); }));
    REP.items = qs.docs.map(d => ({id:d.id, ...d.data(), food:foods.get(d.data().ean)}));
  } catch { REP.err = 'Nie udało się wczytać zgłoszeń. Sprawdź internet i spróbuj ponownie.'; }
  REP.busy = false; renderSheet();
}
function repCard(x){
  const f = x.food;
  const head = `<p class="fx-l num">${esc(x.ean)}</p><p class="fx-h">${esc(f ? fixName(f) : 'Produktu nie ma już w bazie')}</p>`;
  let body = '';
  if (f && x.kind === 'n') body = `<p class="fx-v">Nazwa: „${esc(fixName(f))}” → „${esc(fixName(x))}”</p>`;
  else if (f) body = ['k', 'b', 'w', 't', 'f', 'u'].map(k => { const a = fixVal(k, f), b = fixVal(k, x);
    return `<p class="fx-v num"${a !== b ? ' style="font-weight:700"' : ''}>${FIX_LBL[k]}: ${esc(fixShow(k, a))} → ${esc(fixShow(k, b))}</p>`; }).join('');
  return `<div class="card fixcard">${head}${body}<div class="row">${f ? `<button class="btn sm primary" data-act="repOk" data-id="${esc(x.id)}">Zatwierdź</button>` : ''}<button class="btn sm" data-act="repNo" data-id="${esc(x.id)}">Odrzuć</button></div></div>`;
}
async function repApprove(id){   // → true / false; zmiana produktu i usunięcie zgłoszenia w jednej transakcji
  const x = REP.items.find(i => i.id === id); if (!x || !isOwnerAcc()) return false;
  const fRef = FB.doc(FB.db, 'foods', x.ean), rRef = FB.doc(FB.db, 'reports', id), at = Date.now();
  try {
    await withTimeout(sharedUser());
    await withTimeout(FB.runTransaction(FB.db, async tx => {
      const fs = await tx.get(fRef), rs = await tx.get(rRef);
      if (!fs.exists() || !rs.exists()) throw new Error('brak');
      const d = rs.data();
      tx.update(fRef, d.kind === 'n'
        ? {n:d.n, brand:d.brand, q:phraseKey(d.n).slice(0, 80), s:searchWords(d.n, d.brand), vf:at, at}
        : {u:d.u, k:d.k, b:d.b, w:d.w, t:d.t, f:d.f, vf:at, at});   // porcja, źródło i kod zostają
      tx.delete(rRef);
    }));
  } catch { return false; }
  sharedCache.clear(); FIXC.delete(x.ean); SCAN_CACHE.delete(x.ean);
  return true;
}
// Open Food Facts a produkt ze wspólnej bazy (tylko niepotwierdzony głosami): porównujemy kalorie i makro (błonnik, gdy OFF go podaje)
function offAlt(c, o){
  const m = SHARED_META.get(c.id); if (!m || m.confirmed || !prodOk(o)) return null;
  if (!['k', 'b', 'w', 't', ...(o.f != null ? ['f'] : [])].some(k => fixVal(k, o) !== fixVal(k, c))) return null;
  return {k:o.k, b:o.b, w:o.w, t:o.t, f:o.f == null ? c.f : o.f};
}
function offCardHTML(s){
  const a = s.pid && !s.entry && !inMine(s.pid) && OFF_ALT.get(s.pid); if (!a) return '';
  return `<div class="card fixcard offcard"><p class="fx-l">Open Food Facts (ODbL)</p><p class="fx-h">Open Food Facts podaje inne wartości</p><p class="fx-v num">Na 100 ${prodOf(s.pid).u}: ${fmtN(a.k)} kcal · B ${fmtN(a.b)} · W ${fmtN(a.w)} · T ${fmtN(a.t)}</p>
    <div class="row"><button class="btn sm" data-act="offUse">Użyj tych</button></div></div>`;
}
const dqCards = s => offCardHTML(s) + fixCardHTML(s);
function fixPaint(){
  const s = topSheet(), el = $('#dq-fix'); if (!s || s.type !== 'dietQty' || !el) return;
  const h = dqCards(s); el.innerHTML = h; el.hidden = !h;
}
const DRY_RE = /\b(ryz|makaron|spaghetti|penne|fusilli|farfalle|tagliatelle|kasz|kuskus|couscous|komosa|quinoa|bulgur|platki|fasol|soczewic|ciecierzyc|groch|otreby)/;
const DRY_NOT = /(gotow|w sosie|puszk|konserw|sloik|zup|salatk|chrupi|kukurydzian|czekolad|miodow|musli|granola|baton|chipsy|wafel|ciastk|napoj|jogurt|mleko)/;
const dryHint = p => !!p && p.src === 'scan' && DRY_RE.test(norm(p.n)) && !DRY_NOT.test(norm(p.n));   // etykieta podaje wartości suchego produktu
const DRY_TXT = 'Wartości z etykiety – waż przed gotowaniem';
function gtinOk(d){ let sum = 0; for (let i = 0; i < d.length - 1; i++) sum += +d[d.length - 2 - i] * (i % 2 === 0 ? 3 : 1); return (10 - sum % 10) % 10 === +d[d.length - 1]; }
function normEan(raw, strict){   // 8, 12 (UPC-A → 13 z zerem), 13 lub 14 cyfr; ręcznie wpisany kod sprawdzamy też cyfrą kontrolną
  const d = String(raw || '').replace(/\D/g, '');
  if (![8, 12, 13, 14].includes(d.length) || (strict && !gtinOk(d))) return null;
  return d.length === 12 ? '0' + d : d;
}
const prodOk = p => !!(p.n && p.k != null && p.k >= 0 && p.k <= DLIM.k && [p.b, p.w, p.t].every(x => x != null && x >= 0 && x <= DLIM.mac) && (p.f == null || (p.f >= 0 && p.f <= DLIM.mac)) && p.b + p.w + p.t + (p.f || 0) <= DLIM.sum);
async function offGet(ean){   // obiekt produktu | null (brak w OFF) | 'err'
  const ac = new AbortController(), to = setTimeout(() => ac.abort(), 9000);
  try {
    const r = await fetch(`https://world.openfoodfacts.org/api/v2/product/${ean}.json?fields=product_name,brands,nutriments,serving_quantity,serving_size,quantity`, {signal:ac.signal});
    if (r.status === 404) return null;
    if (!r.ok) return 'err';
    const j = await r.json();
    return j && j.status === 1 && j.product ? j.product : null;
  } catch { return 'err'; } finally { clearTimeout(to); }
}
// waga opakowania z pola `quantity` OFF: „500 g”, „1,5 l”, „6 x 100 g”, „250g (2 x 125 g)” → liczba w g/ml albo null (wymaga jednostki g/kg/ml/cl/dl/l)
function packFromQty(q){
  const m = String(q || '').replace(/,/g, '.').match(/(?:(\d+)\s*[x×*]\s*)?(\d+(?:\.\d+)?)\s*(kg|g|ml|cl|dl|l)\b/i);
  if (!m) return null;
  const mul = { kg:1000, g:1, l:1000, dl:100, cl:10, ml:1 }[m[3].toLowerCase()], v = (m[1] ? +m[1] : 1) * +m[2] * mul;
  return v > 0 && v <= DLIM.qty ? r1(v) : null;
}
function offToProd(ean, o){
  const nu = o.nutriments || {}, nv = k => { const v = nu[k + '_100g']; return v != null && v !== '' && Number.isFinite(+v) ? +v : null; };
  let k = nv('energy-kcal'); if (k == null){ const kj = nv('energy'); if (kj != null) k = kj / 4.184; }
  const um = String(o.quantity || o.serving_size || '').match(/\d\s*(kg|g|ml|cl|dl|l)\b/i), liquid = !!um && /l$/i.test(um[1]), sq = +o.serving_quantity;   // gdy opis ma gramy i mililitry, liczy się pierwsze (E4-17)
  const r = x => x == null ? null : r1(x);
  return {id:ean, n:String(o.product_name || '').trim().slice(0, 80), brand:String(o.brands || '').split(',')[0].trim().slice(0, 60), u:liquid ? 'ml' : 'g',
    k:k == null ? null : Math.round(k), b:r(nv('proteins')), w:r(nv('carbohydrates')), t:r(nv('fat')), f:r(nv('fiber')),
    pg:sq > 0 && sq <= DLIM.qty ? r1(sq) : null, po:sq > 0 && sq <= DLIM.qty ? '1 porcja' : '', src:'scan', ean, off:true, pk:packFromQty(o.quantity)};
}
async function loadZX(){
  if (window.ZXing) return window.ZXing;
  zxP ||= new Promise((res, rej) => {   // biblioteka (dokładna wersja) ładuje się dopiero po wejściu do skanera
    const sc = document.createElement('script'); sc.src = ZX_URL; sc.async = true;
    sc.onload = () => window.ZXing ? res(window.ZXing) : (zxP = null, rej(new Error('zx')));
    sc.onerror = () => { zxP = null; sc.remove(); rej(new Error('zx')); };
    document.head.appendChild(sc);
  });
  return zxP;
}
function zxDecoder(ZX){   // canvas → tekst kodu albo null
  const hints = new Map([[ZX.DecodeHintType.POSSIBLE_FORMATS, [ZX.BarcodeFormat.EAN_13, ZX.BarcodeFormat.EAN_8, ZX.BarcodeFormat.UPC_A]], [ZX.DecodeHintType.TRY_HARDER, true]]);
  if (ZX.MultiFormatReader && ZX.HTMLCanvasElementLuminanceSource && ZX.BinaryBitmap && ZX.HybridBinarizer){
    const rd = new ZX.MultiFormatReader();
    return cv => { try { return rd.decode(new ZX.BinaryBitmap(new ZX.HybridBinarizer(new ZX.HTMLCanvasElementLuminanceSource(cv))), hints).getText(); } catch { return null; } };
  }
  const br = new ZX.BrowserMultiFormatReader(hints);
  return cv => { try { return br.decodeFromCanvas(cv).getText(); } catch { return null; } };
}
function scanStop(){
  scanSeq++;
  if (!SCAN) return;
  clearTimeout(SCAN.t); SCAN.stream.getTracks().forEach(t => t.stop()); SCAN = null;
  const v = $('#scan-v'); if (v) v.srcObject = null;
}
async function scanStart(){
  const s = topSheet(); if (!s || s.type !== 'dietScan' || s.busy) return;
  const seq = scanSeq, st = t => { const el = $('#scan-st'); if (el && seq === scanSeq) el.textContent = t; };
  const box = $('#sheet .scan-box'); if (box) box.hidden = false;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia){ st('Ta przeglądarka nie udostępnia aparatu. Wpisz cyfry kodu poniżej.'); return; }
  st('Uruchamiam aparat…');
  let stream, ZX;
  try {
    [stream, ZX] = await Promise.all([
      navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}, width:{ideal:1280}, height:{ideal:720}}, audio:false}),
      loadZX().catch(() => null)]);
  } catch (e){
    st(e && e.name === 'NotAllowedError' ? 'Brak zgody na aparat. Zezwól na niego w ustawieniach przeglądarki albo wpisz cyfry kodu poniżej.' : 'Nie udało się uruchomić aparatu. Wpisz cyfry kodu poniżej.'); return;
  }
  if (seq !== scanSeq || topSheet() !== s){ stream.getTracks().forEach(t => t.stop()); return; }
  const v = $('#scan-v'); if (!v){ stream.getTracks().forEach(t => t.stop()); return; }
  // bez czytnika aparat nic nie da: wyłączamy go, chowamy podgląd i zostaje pole na cyfry
  const noReader = msg => {
    stream.getTracks().forEach(t => t.stop()); const box = v.closest('.scan-box'); if (box) box.hidden = true;
    st(msg); const i = $('#scan-ean'); if (i) i.focus({preventScroll:true});
  };
  if (!ZX){ noReader('Nie udało się wczytać czytnika kodów (brak internetu?). Wpisz cyfry kodu poniżej.'); return; }
  let dec; try { dec = zxDecoder(ZX); } catch { noReader('Czytnik kodów nie działa w tej przeglądarce. Wpisz cyfry kodu poniżej.'); return; }
  const me = SCAN = {stream, t:0}; v.srcObject = stream; v.muted = true; v.setAttribute('playsinline', ''); v.play().catch(() => {});
  st('Skieruj aparat na kod kreskowy.');
  const cv = document.createElement('canvas'), cx = cv.getContext('2d', {willReadFrequently:true});
  const tick = () => {
    if (SCAN !== me) return;
    if (v.readyState >= 2 && v.videoWidth){
      const w = Math.min(v.videoWidth, 960); cv.width = w; cv.height = Math.round(w * v.videoHeight / v.videoWidth); cx.drawImage(v, 0, 0, cv.width, cv.height);
      const txt = dec(cv), ean = txt && normEan(txt, false);
      if (ean){ scanLookup(ean, false); return; }
    }
    me.t = setTimeout(tick, 150);
  };
  tick();
}
async function scanLookup(raw, strict){
  const s = topSheet(); if (!s || s.type !== 'dietScan' || s.busy) return;
  const st = t => { const el = $('#scan-st'); if (el) el.textContent = t; };
  const ean = normEan(raw, strict);
  if (!ean){ st('Kod ma złą liczbę cyfr albo cyfrę kontrolną – sprawdź cyfry (8, 12 lub 13).'); return; }
  s.busy = true; scanStop(); st('Szukam produktu ' + ean + '…');
  const btn = $('[data-act="scanGo"]'); if (btn) btn.disabled = true;
  try { await scanResolve(s, ean); }
  catch { st('Nie udało się wyszukać produktu. Spróbuj ponownie.'); }
  finally { s.busy = false; if (btn) btn.disabled = false; }
}
// produkt ze wspólnej bazy (jeszcze nie w „Moich”) nie ma wagi opakowania – odczytaj ją z OFF w tle i dopisz do kopii w pamięci;
// przy okazji porównaj wartości (E4-02)
async function packTopUp(ean){
  const c = SCAN_CACHE.get(ean); if (!c || c.pk > 0 || inMine(ean) || !sharedOn()) return;
  const o = await offGet(ean); if (!o || o === 'err') return;
  const c2 = SCAN_CACHE.get(ean); if (!c2 || inMine(ean) || OFF_PICKED.has(ean)) return;
  const pk = packFromQty(o.quantity), alt = offAlt(c2, offToProd(ean, o));
  if (alt) OFF_ALT.set(ean, alt);
  if (pk) SCAN_CACHE.set(ean, {...c2, pk});
  const t = topSheet(); if (!t || t.type !== 'dietQty' || t.pid !== ean || t.entry) return;
  if (pk) renderSheet(); else if (alt) fixPaint();
}
// kolejność: Moje produkty (pole ean) → wspólna baza → Open Food Facts → ręczne wpisanie
async function scanResolve(s, ean){
  const meal = s.meal, day = s.day, alive = () => topSheet() === s;
  const go = fn => { if (alive()){ popSheet(); fn(); const t = topSheet(); if (t) t.viaScan = true; } };   // zamknij skaner, otwórz następny arkusz
  const m = DIET.mine.find(p => p.ean === ean || p.id === ean);
  if (m) return go(() => openDietQty({meal, pid:m.id, day}));
  const store = storeEan(ean);   // kod sklepowy: bez wspólnej bazy
  const sh = store ? false : await sharedGet(ean); if (!alive()) return;
  if (sh){ SCAN_CACHE.set(ean, sh); OFF_PICKED.delete(ean); OFF_ALT.delete(ean); packTopUp(ean); return go(() => openDietQty({meal, pid:ean, day})); }
  const o = await offGet(ean); if (!alive()) return;
  const manual = (note, f, off) => go(() => openSheet({type:'dietProd', id:null, ean, scan:true, off, meal, day, scanNote:(store ? 'Kod sklepowy – produkt zostanie tylko w „Moich produktach”. ' : '') + note, f}));
  const blank = {n:'', brand:'', u:'g', k:'', b:'', w:'', t:'', f:'', pg:'', po:'', pk:''};
  if (o === 'err') return manual(`Nie udało się połączyć z Open Food Facts (brak internetu?). Możesz wpisać wartości z etykiety – kod ${ean} zostanie zapamiętany.`, blank, false);
  if (!o) return manual(`Nie znalazłem kodu ${ean}. Wpisz wartości z etykiety – następnym razem produkt znajdzie się po skanie.`, blank, false);
  const p = offToProd(ean, o);
  if (prodOk(p)){
    const c = cleanProd(p); SCAN_CACHE.set(ean, c); SHARED_META.delete(ean); OFF_ALT.delete(ean); if (!store) SHARED_NEW.set(ean, 'off');
    return go(() => openDietQty({meal, pid:ean, day}));
  }
  const fx = x => x == null ? '' : fmtN(x);
  manual('Open Food Facts nie ma pełnych albo poprawnych wartości odżywczych tego produktu – uzupełnij je z etykiety.',
    {n:p.n, brand:p.brand, u:p.u, k:fx(p.k), b:fx(p.b), w:fx(p.w), t:fx(p.t), f:fx(p.f), pg:p.pg ? fmtN(p.pg) : '', po:p.po, pk:p.pk ? fmtN(p.pk) : ''}, true);
}
document.addEventListener('visibilitychange', () => {   // aparat nie działa w tle
  if (document.visibilityState === 'hidden'){ if (SCAN){ scanStop(); const el = $('#scan-st'); if (el) el.textContent = 'Aparat wyłączony. Wróć do aplikacji, a włączy się sam.'; } }
  else { const s = topSheet(); if (s && s.type === 'dietScan' && !s.busy && !SCAN) scanStart(); }
});

