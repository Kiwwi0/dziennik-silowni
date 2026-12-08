/* ====================== DIETA ======================
   Osobny stan: DIET = {goals, mine, v} (folders/{id}/data/diet) i DAYS = {RRRR-MM-DD: {meals}} (folders/{id}/diet/{dzień}).
   Nie wchodzi do S, bo `state` zapisuje się w całości przy każdej zmianie. Plan i ustalenia: zrodla/DIETA.md. */
const FOODS = JSON.parse(document.getElementById('fooddata').textContent);
FOODS.forEach(f => { f.q = norm(f.n); });
const FOODMAP = new Map(FOODS.map(f => [f.id, f]));
// Posiłki w ciągu dnia: lista każdej osoby (DIET.meals, domyślnie 4), id wpisu w dniu = id posiłku. MEALS = [[id, nazwa]] bieżącej listy.
const DEF_MEALS = [{id:'sn', n:'Śniadanie'}, {id:'ob', n:'Obiad'}, {id:'ko', n:'Kolacja'}, {id:'pr', n:'Przekąski'}];
const MEAL_MAX = 10, MEAL_NAME_MAX = 30;
const MEALS = DEF_MEALS.map(m => [m.id, m.n]);
const mealName = m => (MEALS.find(x => x[0] === m) || [])[1] || 'Inny posiłek';   // posiłek usunięty z listy, ale z wpisami w starych dniach
const mealIdOk = m => typeof m === 'string' && /^[a-z0-9]{1,12}$/.test(m);
function cleanMeals(raw){
  const out = [], seen = new Set();
  if (Array.isArray(raw)) for (const x of raw){
    if (!x || typeof x !== 'object') continue;
    const id = String(x.id || '').toLowerCase().replace(/[^a-z0-9]/g, '').slice(0, 12), n = String(x.n || '').trim().slice(0, MEAL_NAME_MAX);
    if (id && n && !seen.has(id) && out.length < MEAL_MAX){ seen.add(id); out.push({id, n}); }
  }
  return out.length ? out : DEF_MEALS.map(m => ({...m}));
}
function syncMeals(){ MEALS.length = 0; DIET.meals.forEach(m => MEALS.push([m.id, m.n])); }
const DLIM = {k:900, mac:100, sum:105, qty:5000, gk:10000, gmac:1000};
const DIET_WINDOW = 60;   // tyle ostatnich dni wczytujemy z bazy (nie cofamy się dalej, żeby nie nadpisać nie wczytanego dnia)
const r1 = v => Math.round(v * 10) / 10;
const r3 = v => Math.round(v * 1000) / 1000;   // musi być przed `let DAYS = normalizeDays(...)` – cleanEntry woła je przy starcie strony
const clampN = (v, lo, hi) => { v = +v; return Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : lo; };
const dayKeyOk = k => /^\d{4}-\d{2}-\d{2}$/.test(k);
const keyToDate = k => new Date(k + 'T12:00:00');
const shiftKey = (k, n) => { const d = keyToDate(k); d.setDate(d.getDate() + n); return dayKey(d); };
const dietToday = () => dayKey(new Date());
// posiłki można planować do DIET_AHEAD dni do przodu (przyszły dzień = plan: nie liczy się w podsumowaniu tygodnia, bez wody i suplementów)
const DIET_AHEAD = 30;
const dietMaxKey = () => shiftKey(dietToday(), DIET_AHEAD);
const dietKey = () => { const t = dietToday(); return ui.dietDay && ui.dietDay <= dietMaxKey() ? ui.dietDay : t; };
const dietMinKey = () => FIRE ? shiftKey(dietToday(), -(DIET_WINDOW - 1)) : '0000-01-01';
const blankDay = () => ({meals:Object.fromEntries(MEALS.map(([m]) => [m, []]))});

function cleanProd(p){
  if (!p || typeof p !== 'object' || !p.id) return null;
  const o = {id:String(p.id).replace(/[^A-Za-z0-9_-]/g, '').slice(0, 60), n:String(p.n || '').trim().slice(0, 80), brand:String(p.brand || '').trim().slice(0, 60), u:p.u === 'ml' ? 'ml' : 'g',
    k:r1(clampN(p.k, 0, DLIM.k)), b:r1(clampN(p.b, 0, DLIM.mac)), w:r1(clampN(p.w, 0, DLIM.mac)), t:r1(clampN(p.t, 0, DLIM.mac)), f:r1(clampN(p.f, 0, DLIM.mac)),
    pg:p.pg > 0 ? r1(clampN(p.pg, 0.1, DLIM.qty)) : null, po:String(p.po || '').trim().slice(0, 40),
    src:['gen', 'own', 'scan'].includes(p.src) ? p.src : 'own', ean:String(p.ean || '').slice(0, 14), star:!!p.star,
    uses:Math.max(0, Math.floor(+p.uses || 0)), last:Math.max(0, +p.last || 0), ...(p.off ? {off:true} : {}), ...(p.fx ? {fx:true} : {}),
    ...(p.pk > 0 ? {pk:r1(clampN(p.pk, 0.1, DLIM.qty))} : {})};   // pk = waga całego opakowania (g/ml) – tylko w „Moich produktach”, nie we wspólnej bazie   // off = dane z Open Food Facts (atrybucja), fx = wspólna baza poprawiona przez użytkowników (część 2b)
  return o.n && o.id ? o : null;
}
// W bazie „Moje produkty” to mapa {id produktu: produkt} (każdy produkt osobnym polem, zapis scala), lokalnie i w starych
// kopiach – tablica. Czytamy oba kształty.
const byId = (a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
// etap 4.5: woda (dzień: wa w ml; cel: wg) i suplementy (lista osoby sup, odhaczenia dnia sp)
const WATER_MAX = 10000, SUP_MAX = 20, SUP_N = 40, SUP_D = 30;
const cleanWa = v => { const n = Math.round(+v); return Number.isFinite(n) && n > 0 ? Math.min(WATER_MAX, n) : 0; };
const cleanWg = v => { const n = v == null || v === '' ? 0 : cleanWa(v); return n > 0 ? n : null; };
const supIdOk = id => /^[A-Za-z0-9_-]{1,60}$/.test(String(id));
function cleanSp(o){ const out = {}; if (o && typeof o === 'object' && !Array.isArray(o)) for (const [id, v] of Object.entries(o)) if (v === true && supIdOk(id)) out[id] = true; return out; }
function cleanSup(o){   // mapa {id: {id, n, d, o}}, najwyżej SUP_MAX
  const out = {}, list = o && typeof o === 'object' && !Array.isArray(o) ? Object.entries(o).map(([id, x]) => x && typeof x === 'object' ? {...x, id} : null) : [];
  list.forEach((x, i) => {
    if (!x || !supIdOk(x.id)) return;
    const n = String(x.n || '').trim().slice(0, SUP_N);
    if (!n || out[x.id] || Object.keys(out).length >= SUP_MAX) return;
    out[x.id] = {id:String(x.id), n, d:String(x.d || '').trim().slice(0, SUP_D), o:Number.isFinite(+x.o) ? +x.o : i};
  });
  return out;
}
const supList = () => Object.values(DIET.sup).sort((a, b) => a.o - b.o || (a.id < b.id ? -1 : 1));
function normalizeDiet(d){
  const g = (d && d.goals) || {}, gT = (d && d.goalsT) || {}, goal = (v, hi) => { const n = num(v); return n != null && n > 0 ? Math.min(hi, n) : null; };
  const seen = new Set(), mine = [];
  const raw = d && d.mine, list = Array.isArray(raw) ? raw : raw && typeof raw === 'object' ? Object.entries(raw).map(([id, x]) => x && typeof x === 'object' ? {...x, id} : null) : [];
  for (const p of list){ const c = cleanProd(p); if (c && !seen.has(c.id)){ seen.add(c.id); mine.push(c); } }
  mine.sort(byId);
  return {goals:{k:goal(g.k, DLIM.gk), b:goal(g.b, DLIM.gmac), w:goal(g.w, DLIM.gmac), t:goal(g.t, DLIM.gmac)}, goalsT:{k:goal(gT.k, DLIM.gk), b:goal(gT.b, DLIM.gmac), w:goal(gT.w, DLIM.gmac), t:goal(gT.t, DLIM.gmac)}, mine, meals:cleanMeals(d && d.meals), wt:cleanWt(d && d.wt), prof:cleanProf(d && d.prof), tpl:cleanTpl(d && d.tpl), wg:cleanWg(d && d.wg), sup:cleanSup(d && d.sup), v:1};
}
// gotowe posiłki (etap 3.5): mapa {id: {id, n, items:[wpisy bez id/o/m], uses, last}}, w bazie każdy osobnym polem dokumentu diety
const TPL_MAX = 50, TPL_ITEMS = 30, TPL_NAME_MAX = 40;
const tplItem = e => { const c = cleanEntry({...e, id:'x'}); delete c.id; delete c.o; return c; };
function cleanTpl(o){
  const out = {};
  const list = Array.isArray(o) ? o : o && typeof o === 'object' ? Object.entries(o).map(([id, x]) => x && typeof x === 'object' ? {...x, id} : null) : [];
  for (const x of list){
    if (!x || !Array.isArray(x.items)) continue;
    const id = String(x.id || '').replace(/[^A-Za-z0-9_-]/g, '').slice(0, 60), n = String(x.n || '').trim().slice(0, TPL_NAME_MAX);
    const items = x.items.slice(0, TPL_ITEMS).filter(i => i && typeof i === 'object').map(tplItem);
    if (!id || !n || !items.length || out[id] || Object.keys(out).length >= TPL_MAX) continue;
    out[id] = {id, n, items, uses:Math.max(0, Math.floor(+x.uses || 0)), last:Math.max(0, +x.last || 0)};
  }
  return out;
}
// profil do kalkulatora zapotrzebowania: {sex:'m'|'k', by:rok urodzenia, h:wzrost cm, pal, goal:'red'|'utr'|'masa'} (brakujące pola = null)
const PALS = [1.2, 1.375, 1.55, 1.725, 1.9], PROF_GOALS = ['red', 'utr', 'masa'];
function cleanProf(o){
  if (!o || typeof o !== 'object' || Array.isArray(o)) return null;
  const yr = new Date().getFullYear(), by = o.by == null || o.by === '' ? NaN : Math.round(+o.by), h = o.h == null || o.h === '' ? NaN : Math.round(+o.h), pal = +o.pal;
  const p = {sex:o.sex === 'm' || o.sex === 'k' ? o.sex : null, by:Number.isFinite(by) && yr - by >= 14 && yr - by <= 100 ? by : null,
    h:Number.isFinite(h) && h >= 120 && h <= 230 ? h : null, pal:PALS.includes(pal) ? pal : null, goal:PROF_GOALS.includes(o.goal) ? o.goal : null};
  return Object.values(p).some(v => v != null) ? p : null;
}
// masa ciała: {'RRRR-MM-DD': kg}, jeden pomiar na dzień, 30–300 kg co 0,1
const WT_MIN = 30, WT_MAX = 300;
function cleanWt(o){
  const out = {};
  if (o && typeof o === 'object' && !Array.isArray(o)) for (const [k, v] of Object.entries(o)){ const n = +v; if (dayKeyOk(k) && v !== null && Number.isFinite(n) && n >= WT_MIN && n <= WT_MAX) out[k] = r1(n); }
  return out;
}
// o = kolejność w posiłku (czas dodania); id służy jako klucz pola w bazie, więc tylko bezpieczne znaki
function cleanEntry(e, i = 0){
  if (!e || typeof e !== 'object') return null;
  const id = String(e.id || '').replace(/[^A-Za-z0-9-]/g, '').slice(0, 40) || uid();
  // q = liczba sztuk, po = opis porcji, pg = gramy w jednej porcji (tylko wpisy w sztukach); u = 'ml' dla płynów
  const q = e.q > 0 && e.pg > 0 ? {q:Math.round(clampN(e.q, 0, DLIM.qty) * 100) / 100, po:String(e.po || '').slice(0, 40), pg:r1(clampN(e.pg, 0.1, DLIM.qty))} : {};
  // p100 = wartości produktu na 100 g / ml z chwili dodania; tylko komplet czterech liczb (inaczej wpis liczy się po staremu)
  const v = e.p100, full = e.g > 0 && v && typeof v === 'object' && ['k', 'b', 'w', 't'].every(f => typeof v[f] === 'number' && Number.isFinite(v[f]) && v[f] >= 0);
  const p100 = full ? {p100:{k:r3(clampN(v.k, 0, DLIM.k)), b:r3(clampN(v.b, 0, DLIM.mac)), w:r3(clampN(v.w, 0, DLIM.mac)), t:r3(clampN(v.t, 0, DLIM.mac))}} : {};
  return {id, pid:e.pid ? String(e.pid).slice(0, 60) : null, n:String(e.n || 'Szybki wpis').slice(0, 80), g:e.g > 0 ? r1(clampN(e.g, 0, DLIM.qty)) : null,
    k:r1(clampN(e.k, 0, 1e5)), b:r1(clampN(e.b, 0, 1e5)), w:r1(clampN(e.w, 0, 1e5)), t:r1(clampN(e.t, 0, 1e5)), ...p100, o:Number.isFinite(+e.o) ? +e.o : i, ...q, ...(e.u === 'ml' ? {u:'ml'} : {})};
}
// Dzień w pamięci: {meals:{sn:[…], …}}. W bazie: {date, e:{[id]:{…wpis, m:posiłek}}} – każdy wpis to osobne pole,
// więc zapis scala wpisy i nie nadpisze tych, których to urządzenie nie wczytało. Czytamy też stary format {meals}.
function normalizeDay(d){
  const meals = Object.fromEntries(MEALS.map(([m]) => [m, []])), seen = new Set(), tr = d && typeof d === 'object' && typeof d.tr === 'boolean' ? {tr:d.tr} : {};   // tr = dzień treningowy ustawiony ręcznie (brak = automatycznie)   // posiłki spoza listy (usunięte) też zostają
  if (!d || typeof d !== 'object') return {meals, ...tr};
  const wa = cleanWa(d.wa), sp = cleanSp(d.sp), cel = cleanCel(d.cel), ex = {...(wa ? {wa} : {}), ...(Object.keys(sp).length ? {sp} : {}), ...(cel ? {cel} : {})};   // woda (ml), odhaczone suplementy i cel dnia
  const add = (m, x, i) => { const c = cleanEntry(x, i); if (c && !seen.has(c.id)){ seen.add(c.id); (meals[m] ||= []).push(c); } };
  const old = d.meals && typeof d.meals === 'object' ? d.meals : {};
  for (const m of Object.keys(old)) if (mealIdOk(m) && Array.isArray(old[m])) old[m].forEach((x, i) => add(m, x, i));
  if (d.e && typeof d.e === 'object') for (const [id, x] of Object.entries(d.e)) if (x && typeof x === 'object' && mealIdOk(x.m)) add(x.m, {...x, id}, 0);
  for (const m of Object.keys(meals)) meals[m].sort((a, b) => a.o - b.o);
  return {meals, ...tr, ...ex};
}
// cel zapisany z dniem (E4-08): {g:cele zwykłe, gt:cele treningowe}; bez żadnej liczby = brak
function cleanCel(c){
  if (!c || typeof c !== 'object') return null;
  const goal = (v, hi) => { const n = num(v); return n != null && n > 0 ? Math.min(hi, n) : null; };
  const one = o => ({k:goal(o && o.k, DLIM.gk), b:goal(o && o.b, DLIM.gmac), w:goal(o && o.w, DLIM.gmac), t:goal(o && o.t, DLIM.gmac)});
  const g = one(c.g), gt = one(c.gt);
  return [...Object.values(g), ...Object.values(gt)].some(Boolean) ? {g, gt} : null;
}
function normalizeDays(o){ const out = {}; if (o && typeof o === 'object') for (const k of Object.keys(o)) if (dayKeyOk(k)) out[k] = normalizeDay(o[k]); return out; }

let DIET = normalizeDiet(lsKey('diet') ? LS.get(lsKey('diet'), null) : null); syncMeals();
let DAYS = normalizeDays(lsKey('dietDays') ? LS.get(lsKey('dietDays'), {}) : {});
let unsubDiet = null, unsubDays = null, dietDirty = false, dietT = null;
let lastErr = null;   // ostatni błąd synchronizacji (kod techniczny pokazują tylko Ustawienia, E5-11)
function techErr(where, e){ lastErr = {where, code:(e && e.code) || 'błąd', at:Date.now()}; }
let dietErr = '';                // kod błędu odczytu dokumentu diety z bazy (puste = brak błędu)
const DIET_RETRY_MS = 5000, DIET_RETRY_MAX = 6;   // ponowienie nieudanego zapisu: po 5, 10, 20, 40, 60, 60 s
let dietFails = 0, dietGen = 0, daysSeen = false, dietWarned = false;   // dietGen rośnie przy każdym otwarciu / zamknięciu konta
let dietLoaded = false;          // dokument data/diet przyszedł już z bazy (albo z jej pamięci na tym urządzeniu)
// Zmiany w „Moich produktach” i celach czekają na wysłanie: produkty (id) do zapisu / usunięcia i znacznik celów.
// Zapis scala pola dokumentu (merge), więc dwa urządzenia nie nadpisują się nawzajem.
const dietPut = new Set(), dietDel = new Set();
const wtPut = new Set(), wtDel = new Set();   // dni pomiarów masy ciała do zapisu / usunięcia
const tplPut = new Set(), tplDel = new Set();   // gotowe posiłki do zapisu / usunięcia (id)
const supPut = new Set(), supDel = new Set();   // suplementy do zapisu / usunięcia (id)
let dietWgDirty = false;                        // cel wody czeka na zapis
const waPend = new Map();                       // dzień → licznik zapisu wody (jeden zapis po serii stuknięć)
const waDelta = new Map(), waAbs = new Set();    // dzień → przyrost do wysłania (+/−) albo dokładna wartość do wpisania (z okna „Woda”)
let dietGoalsDirty = false, dietGoalsTDirty = false, dietMealsDirty = false, dietProfDirty = false, DIET_OLD = false;   // DIET_OLD: w bazie stary format (tablica, v:1) – jednorazowo zamieniamy cały dokument
const DAY_OLD = new Set();       // dni zapisane w bazie starym formatem {meals} – przy najbliższym zapisie przechodzą na nowy
const dayOf = k => DAYS[k] || blankDay();
// dwa warianty tego samego dnia → suma wpisów (wg id; wpis z b wygrywa, także gdy zmienił posiłek)
function mergeDays(a, b){
  const all = new Map(), out = blankDay();
  for (const day of [a, b]) for (const m of Object.keys(day.meals)) for (const e of day.meals[m]) all.set(e.id, {e, m});
  for (const {e, m} of all.values()) (out.meals[m] ||= []).push(e);
  for (const m of Object.keys(out.meals)) out.meals[m].sort((x, y) => x.o - y.o);
  const tr = typeof b.tr === 'boolean' ? b.tr : a.tr; if (typeof tr === 'boolean') out.tr = tr;
  const wa = a.wa || b.wa; if (wa) out.wa = wa;   // woda: zostaje wartość z a (obecnej), inaczej z b
  const sp = {...(a.sp || {}), ...(b.sp || {})}; if (Object.keys(sp).length) out.sp = sp;   // suplementy: suma odhaczeń
  const cel = b.cel || a.cel; if (cel) out.cel = cel;   // cel dnia: z bazy (b), inaczej z tego urządzenia
  return out;
}
/* ---------- eksport do Excela (CSV, E7-03) i zapis kopii do pliku (E1-15) ----------
   Układ dla polskiego Excela: średnik, przecinek dziesiętny, UTF-8 ze znacznikiem BOM, tekst w cudzysłowach (cudzysłów w tekście podwojony), linie CRLF.
   Tekst zaczynający się od = + - @ dostaje z przodu apostrof (Excel nie wykona go jak formuły – nazwy planów mogą przyjść z cudzego kodu). */
const CSV_SEP = ';';
const csvNum = v => v == null || v === '' || !Number.isFinite(+v) ? '' : String(Math.round(+v * 1000) / 1000).replace('.', ',');
function csvTxt(v){
  let x = String(v ?? '').replace(/\r\n|\r|\n/g, ' ');
  if (/^[=+\-@\t]/.test(x)) x = "'" + x;
  return '"' + x.replace(/"/g, '""') + '"';
}
const csvFile = (head, rows) => '﻿' + [head.map(csvTxt), ...rows].map(r => r.join(CSV_SEP)).join('\r\n') + '\r\n';
// treningi: jeden wiersz na serię; od najstarszego; seria na czas ma sekundy, seria na powtórzenia – powtórzenia i zapas
function csvSessions(list){
  const rows = [];
  for (const s of [...(list || [])].sort((a, b) => String(a.date).localeCompare(String(b.date)))){
    const when = localDT(s.date).replace('T', ' '), plan = s.planName || s.dayName || '';
    for (const e of sessEx(s)){
      const g = getEx(e.exId), name = g && !g.missing ? g.name : e.name;
      e.sets.forEach((q, j) => rows.push([csvTxt(when), csvTxt(plan), csvTxt(name), csvNum(j + 1), csvNum(q.kg), csvNum(q.reps), csvNum(q.sec), csvNum(q.rir)]));
    }
  }
  return csvFile(['data', 'plan', 'ćwiczenie', 'numer serii', 'kg', 'powtórzenia', 'sekundy', 'zapas powtórzeń'], rows);
}
// dziennik diety: jeden wiersz na wpis; od najstarszego dnia, posiłki w kolejności z listy; ilość w g albo ml
function csvDiet(days){
  const rows = [], names = new Map(MEALS);
  for (const k of Object.keys(days || {}).filter(dayKeyOk).sort()){
    const d = days[k], ms = [...MEALS.map(m => m[0]), ...Object.keys(d.meals || {}).filter(m => !names.has(m))];
    for (const m of ms) for (const e of (d.meals && d.meals[m]) || [])
      rows.push([csvTxt(k), csvTxt(names.get(m) || m), csvTxt(e.n), csvNum(e.g), csvTxt(e.g > 0 ? (e.u === 'ml' ? 'ml' : 'g') : ''), csvNum(e.k), csvNum(e.b), csvNum(e.w), csvNum(e.t)]);
  }
  return csvFile(['data', 'posiłek', 'produkt', 'ilość', 'jednostka', 'kcal', 'białko', 'węglowodany', 'tłuszcz'], rows);
}
function bkFileName(what){
  const acc = FIRE && FOLDER ? '-' + norm(FOLDER.name).replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') : '';
  const kind = what === 'treningi' ? 'treningi' : what === 'dieta' ? 'dieta' : 'kopia';
  return `dziennik-silowni-${kind}${acc.length > 1 ? acc : ''}-${dayKey(new Date())}.${what === 'kopia' ? 'json' : 'csv'}`;
}
// iPhone (ekran dotykowy z obsługą udostępniania plików): arkusz udostępniania z plikiem; komputer: zwykłe pobranie.
// → 'shared' | 'download' | 'cancel' (zamknięty arkusz = nic nie zapisano)
async function fileSave(name, text, mime){
  let file = null; try { file = new File([text], name, {type:mime}); } catch {}
  if (file && navigator.share && navigator.canShare && matchMedia('(pointer: coarse)').matches){
    try { if (navigator.canShare({files:[file]})){ await navigator.share({files:[file], title:name}); return 'shared'; } }
    catch (e){ if (e && e.name === 'AbortError') return 'cancel'; }   // inny błąd (np. wygasłe stuknięcie): zwykłe pobranie poniżej
  }
  const url = URL.createObjectURL(file || new Blob([text], {type:mime}));
  const a = document.createElement('a'); a.href = url; a.download = name; a.rel = 'noopener'; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
  return 'download';
}
const bkLast = () => { const k = lsKey('bkAt'), v = k ? LS.get(k, 0) : 0; return v ? `Ostatnia kopia do pliku: ${fmtDate(new Date(v).toISOString(), {day:'numeric', month:'long', year:'numeric'})}.` : 'Kopii do pliku nie zapisano jeszcze z tego urządzenia.'; };
function backupBox(s){
  if (s.busy) return '<p class="note">Przygotowuję kopię…</p>';
  if (s.exp) return `<p class="note">${esc(s.expInfo)} Zapisz plik w aplikacji Pliki albo na Dysku Google. ${esc(bkLast())}</p>
    <div class="row"><button class="btn sm primary" data-act="exportFile" data-what="kopia">Zapisz kopię do pliku</button><button class="btn sm" data-act="exportCopy">Kopiuj tekst</button><button class="btn sm" data-act="exportReset">Przygotuj od nowa</button></div>
    <h3 class="h3">Eksport do Excela (CSV)</h3>
    <p class="note">Pliki do otwarcia w Excelu: jeden wiersz na serię albo na wpis diety. To nie jest kopia zapasowa – nie wczytasz ich z powrotem do aplikacji.</p>
    <div class="row"><button class="btn sm" data-act="exportFile" data-what="treningi">Treningi (CSV)</button><button class="btn sm" data-act="exportFile" data-what="dieta">Dieta (CSV)</button></div>
    <details><summary class="note">Tekst kopii (do wklejenia)</summary><textarea class="input" id="exp" readonly>${esc(s.exp)}</textarea></details>`;
  return `<p class="note">Darmowa baza nie robi kopii za Ciebie, więc zapisuj plik raz w miesiącu. Kopia zawiera plany, wszystkie treningi i całą dietę, także to, czego to urządzenie jeszcze nie wczytało z konta. Najpierw ją przygotuj, potem zapisz do pliku. ${esc(bkLast())}</p>
    <div class="row"><button class="btn sm" data-act="exportPrep">Przygotuj kopię</button></div>`;
}
/* Przypomnienie o kopii: raz na BK_DAYS dni, gdy minął miesiąc od ostatniej kopii do pliku (albo od pierwszego sprawdzenia na tym koncie), zamykane. */
const BK_DAYS = 30;
function bkRemindMaybe(){
  try {
    const box = $('#bkrem'); if (!box || !box.hidden) return;
    const a = $('#a2hs'); if (a && !a.hidden) return;   // jedna podpowiedź naraz
    const kAt = lsKey('bkAt'), kAsk = lsKey('bkAsk'), kSince = lsKey('bkSince'); if (!kAt) return;
    if (!SESS.length && !S.plans.length && !S.custom.length) return;
    const now = Date.now(); let since = LS.get(kSince, 0);
    if (!since){ since = now; LS.set(kSince, now); }
    if (now - Math.max(LS.get(kAt, 0), since) < BK_DAYS * 864e5) return;
    const ask = LS.get(kAsk, 0); if (ask && now - ask < BK_DAYS * 864e5) return;
    LS.set(kAsk, now); box.hidden = false;
  } catch {}
}
const bkRemindSoon = () => setTimeout(bkRemindMaybe, 1500);
const bkHideReminder = () => { const b = $('#bkrem'); if (b) b.hidden = true; };
const bkRefresh = s => { const el = $('#bk-box'), top = topSheet(); if (el && top && top.type === 'settings' && (!s || top === s)) el.innerHTML = backupBox(top); };
const dayW = k => DAYS[k] || (DAYS[k] = blankDay());
// dzień treningowy: znacznik ręczny (DAYS[k].tr) albo automatycznie – zapisany trening z tą datą / trwający trening dzisiaj
function isTrainDay(k){
  const d = DAYS[k]; if (d && typeof d.tr === 'boolean') return d.tr;
  if (SESS.some(x => x && x.date && dayKey(new Date(x.date)) === k)) return true;
  return !!(ACTIVE && k === dietToday() && dayKey(new Date(ACTIVE.startedAt)) === k && (!ACTIVE.folder || !FOLDER || ACTIVE.folder === FOLDER.id));
}
// cele obowiązujące w dniu k: dzień miniony – te zapisane z dniem (gdy są), dziś i dni do przodu – obecne
function goalSetOf(k){ const c = k < dietToday() && DAYS[k] && DAYS[k].cel; return c || {g:DIET.goals, gt:DIET.goalsT}; }
// cel dnia: w dzień treningowy – cele treningowe (brakujące makro ze zwykłych), inaczej zwykłe
function goalsFor(k){
  const {g:G, gt:T} = goalSetOf(k);
  if (!T || !(T.k || T.b || T.w || T.t) || !isTrainDay(k)) return G;
  return {k:T.k ?? G.k, b:T.b ?? G.b, w:T.w ?? G.w, t:T.t ?? G.t};
}

// Wołać PRZED dopisaniem wpisów do dnia. Zwraca pole `cel` dla persistDay, gdy dzień właśnie dostał (albo odświeżył) swój cel.
// Dzień miniony dostaje cel tylko przy pierwszym wpisie; dzień dzisiejszy i przyszły trwa, więc ma zawsze obecny.
function stampGoal(k){
  const past = k < dietToday(), d = DAYS[k];
  if (fireOn() && (!dietLoaded || (past && !daysSeen))) return undefined;   // nie znamy jeszcze celów albo zawartości dnia z bazy
  if (past && d && (d.cel || Object.values(d.meals).flat().length)) return undefined;
  const c = cleanCel({g:DIET.goals, gt:DIET.goalsT});
  if (!c || (d && JSON.stringify(d.cel) === JSON.stringify(c))) return undefined;
  dayW(k).cel = c; return {cel:clone(c)};
}
// zmiana celów: dziś i dni do przodu jeszcze się nie skończyły, więc dostają nowy cel; dni minione zostają przy swoim
function restampGoals(){
  const today = dietToday(), c = cleanCel({g:DIET.goals, gt:DIET.goalsT});
  for (const k of Object.keys(DAYS)){
    const d = DAYS[k];
    if (k < today || (!d.cel && !Object.values(d.meals).flat().length) || JSON.stringify(d.cel || null) === JSON.stringify(c)) continue;
    if (c) d.cel = c; else delete d.cel;
    persistDay(k, [], [], undefined, {cel:c ? clone(c) : null});
  }
}

/* ---------- zapis ---------- */
// co się zmieniło (każde pole opcjonalne):
// put / del = id produktów z „Moich” dodanych/zmienionych / usuniętych;  goals / goalsT = cele zwykłe / treningowe
// meals = lista posiłków;  prof = profil kalkulatora;  wg = cel wody
// wtPut / wtDel = dni pomiarów masy ciała;  tplPut / tplDel = id gotowych posiłków;  supPut / supDel = id suplementów
function persistDiet({put = [], del = [], goals = false, meals = false, wtPut:wp = [], wtDel:wd = [], prof = false, goalsT = false, tplPut:tp = [], tplDel:td = [], wg = false, supPut:sp = [], supDel:sd = []} = {}){
  const k = lsKey('diet'); if (k) LS.set(k, DIET);
  if (!fireOn()) return;
  for (const id of put){ dietPut.add(id); dietDel.delete(id); }
  for (const id of del){ dietDel.add(id); dietPut.delete(id); }
  if (goals) dietGoalsDirty = true;
  if (goalsT) dietGoalsTDirty = true;
  if (meals) dietMealsDirty = true;
  if (prof) dietProfDirty = true;
  for (const k of wp){ wtPut.add(k); wtDel.delete(k); }
  for (const k of wd){ wtDel.add(k); wtPut.delete(k); }
  for (const id of tp){ tplPut.add(id); tplDel.delete(id); }
  for (const id of td){ tplDel.add(id); tplPut.delete(id); }
  if (wg) dietWgDirty = true;
  for (const id of sp){ supPut.add(id); supDel.delete(id); }
  for (const id of sd){ supDel.add(id); supPut.delete(id); }
  if (!dietWgDirty && !supPut.size && !supDel.size && !dietPut.size && !dietDel.size && !dietGoalsDirty && !dietGoalsTDirty && !dietMealsDirty && !dietProfDirty && !wtPut.size && !wtDel.size && !tplPut.size && !tplDel.size) return;
  dietFails = 0;   // nowa zmiana: pełna seria ponowień od początku
  dietDirty = true; clearTimeout(dietT); dietT = setTimeout(flushDiet, 600);
}
function flushDiet(){
  clearTimeout(dietT);
  if (!dietDirty || !fireOn()) return;
  dietDirty = false;
  const put = [...dietPut], del = [...dietDel], goals = dietGoalsDirty, goalsT = dietGoalsTDirty, meals = dietMealsDirty, prof = dietProfDirty, old = DIET_OLD, G = DIET.goals, T = DIET.goalsT;
  const wp = [...wtPut], wd = [...wtDel], tp = [...tplPut], td = [...tplDel], wgF = dietWgDirty, sp = [...supPut], sd = [...supDel];
  dietWgDirty = false; supPut.clear(); supDel.clear();
  dietPut.clear(); dietDel.clear(); dietGoalsDirty = false; dietMealsDirty = false; dietProfDirty = false; dietGoalsTDirty = false; wtPut.clear(); wtDel.clear(); tplPut.clear(); tplDel.clear();
  const ref = FB.doc(FB.db, 'folders', FOLDER.id, 'data', 'diet'), gdoc = {k:G.k ?? null, b:G.b ?? null, w:G.w ?? null, t:G.t ?? null}, tdoc = {k:T.k ?? null, b:T.b ?? null, w:T.w ?? null, t:T.t ?? null};
  let job;
  if (old){   // stary format: jednorazowo cały dokument w nowym kształcie (mapa produktów)
    const mine = {}; for (const x of DIET.mine) mine[x.id] = clone(x);
    DIET_OLD = false; job = FB.setDoc(ref, {v:2, goals:gdoc, goalsT:tdoc, mine, meals:clone(DIET.meals), wt:{...DIET.wt}, tpl:clone(DIET.tpl), wg:DIET.wg ?? null, sup:clone(DIET.sup), ...(DIET.prof ? {prof:clone(DIET.prof)} : {})});
  } else {
    const data = {v:2}, mine = {};
    if (goals) data.goals = gdoc;
    if (goalsT) data.goalsT = tdoc;
    if (prof && DIET.prof) data.prof = clone(DIET.prof);   // profil zapisuje się w całości (małe pole)
    if (meals) data.meals = clone(DIET.meals);   // lista posiłków zapisuje się w całości (ostatnia zmiana wygrywa)
    for (const id of put){ const x = DIET.mine.find(p => p.id === id); if (x) mine[id] = clone(x); }
    for (const id of del) mine[id] = FB.deleteField();
    if (Object.keys(mine).length) data.mine = mine;
    const wt = {};
    for (const k of wp) if (DIET.wt[k] != null) wt[k] = DIET.wt[k];
    for (const k of wd) wt[k] = FB.deleteField();
    if (Object.keys(wt).length) data.wt = wt;   // zagnieżdżona mapa z merge: zmieniają się tylko te dni
    const tpl = {};   // gotowe posiłki: każdy osobnym polem (lista składników to tablica – zapisuje się w całości)
    for (const id of tp) if (DIET.tpl[id]) tpl[id] = clone(DIET.tpl[id]);
    for (const id of td) tpl[id] = FB.deleteField();
    if (Object.keys(tpl).length) data.tpl = tpl;
    if (wgF) data.wg = DIET.wg ?? null;   // cel wody (ml) albo null
    const sup = {};   // suplementy: każdy osobnym polem
    for (const id of sp) if (DIET.sup[id]) sup[id] = clone(DIET.sup[id]);
    for (const id of sd) sup[id] = FB.deleteField();
    if (Object.keys(sup).length) data.sup = sup;
    job = FB.setDoc(ref, data, {merge:true});
  }
  const gen = dietGen;
  job.then(() => { if (gen === dietGen) dietFails = 0; }, () => {   // nie poszło: zmiany wracają do kolejki i idą ponownie po chwili
    if (gen !== dietGen){ toastErr('Nie udało się zapisać diety na koncie.'); return; }   // konto już zamknięte: nie mieszamy kolejki innego konta
    put.forEach(id => dietPut.add(id)); del.forEach(id => dietDel.add(id)); if (goals) dietGoalsDirty = true; if (goalsT) dietGoalsTDirty = true; if (meals) dietMealsDirty = true; if (prof) dietProfDirty = true; if (old) DIET_OLD = true;
    wp.forEach(k => { if (!wtDel.has(k)) wtPut.add(k); }); wd.forEach(k => { if (!wtPut.has(k)) wtDel.add(k); });
    tp.forEach(id => { if (!tplDel.has(id)) tplPut.add(id); }); td.forEach(id => { if (!tplPut.has(id)) tplDel.add(id); });
    if (wgF) dietWgDirty = true; sp.forEach(id => { if (!supDel.has(id)) supPut.add(id); }); sd.forEach(id => { if (!supPut.has(id)) supDel.add(id); });
    dietFails++;
    if (dietFails <= DIET_RETRY_MAX){
      if (dietFails === 1) toastErr('Nie udało się zapisać diety na koncie. Spróbuję ponownie za chwilę.');
      dietDirty = true; clearTimeout(dietT); dietT = setTimeout(flushDiet, Math.min(60000, DIET_RETRY_MS * 2 ** (dietFails - 1)));
    } else { dietDirty = true; toastErr('Nadal nie udaje się zapisać diety na koncie. Spróbuję przy następnej zmianie.'); }
  });
}
// put = id wpisów dodanych/zmienionych, del = id usuniętych. Zapis scala (merge), więc wpisy z innych urządzeń
// i dni spoza wczytanych 60 dni zostają nienaruszone.
// E6-05: kopia lokalna dni diety na koncie w bazie trzyma tylko okno DIET_WINDOW dni (starsze dni są w bazie i w kopii zapasowej); poza bazą (tryb lokalny) to jedyne miejsce, więc bez przycinania
const dietLsDays = () => { if (store.mode !== 'fire') return DAYS; const min = shiftKey(dietToday(), -(DIET_WINDOW - 1)); return Object.fromEntries(Object.entries(DAYS).filter(([k]) => k >= min)); };
function persistDay(k, put = [], del = [], tr, x){   // x: dodatkowe pola dnia ({wa:1250}, {sp:{id:true|null}}); null = usuń pole   // tr: undefined = bez zmian, true/false = ustaw ręcznie, null = wróć do automatu
  const lk = lsKey('dietDays'); if (lk) LS.set(lk, dietLsDays());
  if (!fireOn()) return;
  const old = DAY_OLD.has(k), e = {};
  for (const m of Object.keys(dayOf(k).meals)) for (const x of dayOf(k).meals[m]) if (old || put.includes(x.id)){
    const ent = {...clone(x), m};
    for (const f of ['q', 'po', 'pg', 'u']) if (!(f in ent)) ent[f] = FB.deleteField();   // pola opcjonalne: scalanie samo ich nie usuwa
    e[x.id] = ent;
  }
  for (const id of del) e[id] = FB.deleteField();
  const data = {date:k}; if (Object.keys(e).length) data.e = e;   // pusta mapa przy merge ZASTĘPUJE całe e (kasuje wpisy dnia) – wysyłamy e tylko, gdy coś w nim jest
  if (tr !== undefined) data.tr = tr === null ? FB.deleteField() : tr;
  if (x) for (const [f, v] of Object.entries(x)){
    if (v === null) data[f] = FB.deleteField();
    else if (v && v.constructor === Object) data[f] = Object.fromEntries(Object.entries(v).map(([i, y]) => [i, y === null ? FB.deleteField() : y]));
    else data[f] = v;
  }
  if (old){ data.meals = FB.deleteField(); DAY_OLD.delete(k); }
  FB.setDoc(FB.doc(FB.db, 'folders', FOLDER.id, 'diet', k), data, {merge:true}).catch(() => toastErr('Nie udało się zapisać dnia na koncie.'));
}
// zanim przyjdzie dokument z bazy, nie wiadomo, czy nie jest w starym formacie (v:1, tablica `mine`) – zapis scalający
// zastąpiłby wtedy tablicę i stracilibyśmy produkty; formularze pokazywałyby też nieaktualne cele z tego urządzenia
function dietCanEdit(){
  if (!fireOn() || dietLoaded) return true;
  if (dietErr) toastErr(dietErr === 'permission-denied' ? 'Brak dostępu do diety na tym koncie. Wejdź na konto ponownie (PIN). Szczegóły są w Ustawieniach.' : 'Dieta nie wczytała się z konta. Sprawdź internet i odśwież stronę. Szczegóły są w Ustawieniach.');
  else toast('Chwila, wczytuję dietę z konta… Jeśli trwa długo, sprawdź internet.');
  return false;
}
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden'){ flushDiet(); waFlushAll(); } });
// woda: zmiana od razu w pamięci, zapis do bazy ok. 600 ms po ostatnim stuknięciu
// rel = true: przycisk +/− (do bazy idzie przyrost, więc stuknięcia z dwóch urządzeń się sumują); false: dokładna wartość
function setWater(key, v, rel){
  v = Math.max(0, Math.min(WATER_MAX, Math.round(v)));
  const d = dayW(key), was = d.wa || 0; if (v) d.wa = v; else delete d.wa;
  if (rel && !waAbs.has(key)) waDelta.set(key, (waDelta.get(key) || 0) + v - was);
  else if (!rel){ waAbs.add(key); waDelta.delete(key); }
  const lk = lsKey('dietDays'); if (lk) LS.set(lk, dietLsDays());
  if (!fireOn()) return;
  clearTimeout(waPend.get(key)); waPend.set(key, setTimeout(() => waFlush(key), 600));
}
function waFlush(key){
  if (!waPend.has(key)) return;
  clearTimeout(waPend.get(key)); waPend.delete(key);
  const abs = waAbs.delete(key), dl = waDelta.get(key) || 0; waDelta.delete(key); if (!fireOn()) return;
  if (abs) persistDay(key, [], [], undefined, {wa:(DAYS[key] && DAYS[key].wa) || null});
  else if (dl) persistDay(key, [], [], undefined, {wa:FB.increment(dl)});
}
function waFlushAll(){ for (const k of [...waPend.keys()]) waFlush(k); }
function waClear(){ waPend.forEach(h => clearTimeout(h)); waPend.clear(); waDelta.clear(); waAbs.clear(); }
function dietUnwatch(){ if (unsubDiet) unsubDiet(); if (unsubDays) unsubDays(); unsubDiet = unsubDays = null; }
// najpierw wysyłamy to, co czeka (wodę i dokument diety), dopiero potem czyścimy; wołać, póki FOLDER wskazuje to konto
function dietClose(){ flushDiet(); waFlushAll(); dietGen++; dietFails = 0; daysSeen = false; dietWarned = false; waClear(); dietWgDirty = false; supPut.clear(); supDel.clear(); dietUnwatch(); clearTimeout(dietT); dietDirty = false; dietLoaded = false; dietErr = ''; dietPut.clear(); dietDel.clear(); dietGoalsDirty = false; DIET_OLD = false; dietMealsDirty = false; dietProfDirty = false; dietGoalsTDirty = false; wtPut.clear(); wtDel.clear(); tplPut.clear(); tplDel.clear(); DAY_OLD.clear(); DIET = normalizeDiet(null); syncMeals(); DAYS = {}; ui.dietDay = null; }
function dietOpen(fid){
  waClear(); dietWgDirty = false; supPut.clear(); supDel.clear(); dietUnwatch(); dietDirty = false; dietLoaded = false; dietGen++; dietFails = 0; daysSeen = false; dietWarned = false; DAY_OLD.clear(); clearTimeout(dietT); dietErr = ''; dietPut.clear(); dietDel.clear(); dietGoalsDirty = false; DIET_OLD = false; dietMealsDirty = false; dietProfDirty = false; dietGoalsTDirty = false; wtPut.clear(); wtDel.clear(); tplPut.clear(); tplDel.clear();
  DIET = normalizeDiet(LS.get(lsKey('diet'), null)); syncMeals(); DAYS = normalizeDays(LS.get(lsKey('dietDays'), {})); ui.dietDay = null;
  { const keep = dietLsDays(); if (Object.keys(keep).length !== Object.keys(DAYS).length) LS.set(lsKey('dietDays'), keep); }   // E6-05: starsze dni (z wersji bez przycinania) schodzą z kopii lokalnej
  // includeMetadataChanges: przy pamięci podręcznej bazy brak dokumentu przychodzi najpierw z pamięci (fromCache:true),
  // a potwierdzenie z serwera to zmiana samych metadanych – bez tej opcji nie wywołałoby funkcji i dietLoaded zostałoby false
  unsubDiet = FB.onSnapshot(FB.doc(FB.db, 'folders', fid, 'data', 'diet'), {includeMetadataChanges:true}, snap => {
    if (!FOLDER || FOLDER.id !== fid) return;
    const wasLoaded = dietLoaded; dietErr = '';
    if (snap.exists() || !snap.metadata.fromCache) dietLoaded = true;
    if (!wasLoaded && dietLoaded && ui.tab === 'historia') render();   // włącza przycisk „Waga” w karcie masy ciała
    if (!snap.exists()) return;
    const raw = snap.data() || {}; DIET_OLD = raw.v !== 2;
    const inc = normalizeDiet(raw);
    // zmiany z tego urządzenia, jeszcze nie wysłane, mają pierwszeństwo nad tym, co przyszło z bazy
    for (const id of dietPut){ const x = DIET.mine.find(p => p.id === id), i = inc.mine.findIndex(p => p.id === id); if (x){ if (i >= 0) inc.mine[i] = x; else inc.mine.push(x); } }
    if (dietDel.size) inc.mine = inc.mine.filter(p => !dietDel.has(p.id));
    if (dietGoalsDirty) inc.goals = DIET.goals;
    if (dietGoalsTDirty) inc.goalsT = DIET.goalsT;
    if (dietMealsDirty) inc.meals = DIET.meals;
    if (dietProfDirty) inc.prof = DIET.prof;
    for (const k of wtPut) if (DIET.wt[k] != null) inc.wt[k] = DIET.wt[k];
    for (const k of wtDel) delete inc.wt[k];
    for (const id of tplPut) if (DIET.tpl[id]) inc.tpl[id] = DIET.tpl[id];
    for (const id of tplDel) delete inc.tpl[id];
    if (dietWgDirty) inc.wg = DIET.wg;
    for (const id of supPut) if (DIET.sup[id]) inc.sup[id] = DIET.sup[id];
    for (const id of supDel) delete inc.sup[id];
    inc.mine.sort(byId);
    const sig = d => JSON.stringify([d.goals, d.goalsT, d.mine.slice().sort(byId), d.meals, Object.entries(d.wt).sort(), d.prof, Object.entries(d.tpl).sort(), d.wg, Object.entries(d.sup).sort()]);
    if (sig(inc) !== sig(DIET)){ DIET = inc; syncMeals(); LS.set(lsKey('diet'), DIET); dietRefresh(); }
  }, e => { if (!FOLDER || FOLDER.id !== fid) return; dietErr = (e && e.code) || 'błąd'; techErr('dieta', e); dietListenErr(e); });
  const q = FB.query(FB.collection(FB.db, 'folders', fid, 'diet'), FB.where('date', '>=', dietMinKey()));
  unsubDays = FB.onSnapshot(q, snap => {
    if (!FOLDER || FOLDER.id !== fid) return;
    daysSeen = true;
    let ch = false;
    for (const c of snap.docChanges()){
      const k = c.doc.id; if (!dayKeyOk(k)) continue;
      if (c.type === 'removed'){ if (DAYS[k]){ delete DAYS[k]; ch = true; } continue; }
      const raw = c.doc.data() || {}; if (raw.meals) DAY_OLD.add(k); else DAY_OLD.delete(k);
      const inc = normalizeDay(raw);
      if (waPend.has(k)){ const w = (DAYS[k] && DAYS[k].wa) || 0; if (w) inc.wa = w; else delete inc.wa; }   // woda czeka na zapis: zostaje wartość z tego urządzenia
      if (JSON.stringify(inc) !== JSON.stringify(DAYS[k])){ DAYS[k] = inc; ch = true; }
    }
    if (ch){ LS.set(lsKey('dietDays'), dietLsDays()); dietRefresh(); }
  }, e => { if (FOLDER && FOLDER.id === fid) dietListenErr(e); });
}
// nasłuch diety padł (Firestore go nie wznawia): jeden krótki komunikat na otwarcie konta
function dietListenErr(e){
  if (dietWarned) return; dietWarned = true;
  techErr('dieta', e);
  toastErr('Dieta przestała się synchronizować z kontem. Odśwież stronę. Szczegóły są w Ustawieniach.');
}
// dane przyszły z bazy: odśwież widok diety (arkusze rysują się osobno, więc otwarty arkusz zostaje bez zmian)
function dietRefresh(){ if (ui.tab === 'dieta' || ui.tab === 'historia') render(); }

/* ---------- produkty i przeliczanie ---------- */
const prodOf = id => DIET.mine.find(p => p.id === id) || (FOODMAP.has(id) ? {...FOODMAP.get(id), brand:'', src:'gen', ean:'', star:false, uses:0, last:0} : SCAN_CACHE.get(id) || null);
const inMine = id => DIET.mine.some(p => p.id === id);
function ensureMine(p){
  let m = DIET.mine.find(x => x.id === p.id);
  if (!m){ m = cleanProd({...p, q:undefined}); DIET.mine.push(m); }
  return m;
}
const macroFor = (p, g) => ({k:r1(p.k * g / 100), b:r1(p.b * g / 100), w:r1(p.w * g / 100), t:r1(p.t * g / 100)});
const per100 = p => ({k:r3(p.k), b:r3(p.b), w:r3(p.w), t:r3(p.t)});   // kopia wartości produktu trzymana we wpisie (E4-07)
const mineSort = (a, b) => (b.star - a.star) || (b.uses - a.uses) || (b.last - a.last) || a.n.localeCompare(b.n, 'pl');
const sumOf = list => list.reduce((a, e) => ({k:a.k + e.k, b:a.b + e.b, w:a.w + e.w, t:a.t + e.t}), {k:0, b:0, w:0, t:0});
const dayTotals = k => sumOf(Object.values(dayOf(k).meals).flat());
const fmtG = n => fmtN(Math.round(n));
const sumWarn = p => p.k > 30 && Math.abs(4 * p.b + 4 * p.w + 9 * p.t - p.k) > 0.15 * p.k;
function findEntry(k, id){ for (const m of Object.keys(dayOf(k).meals)){ const e = dayOf(k).meals[m].find(x => x.id === id); if (e) return {e, m}; } return null; }

/* ---------- widok zakładki ---------- */
function dietBar(val, goal, sm){
  const over = goal > 0 && val > goal + 1e-9, pct = goal > 0 ? Math.min(100, Math.round(val / goal * 100)) : 0;
  return `<div class="dt-meter${sm ? ' sm' : ''}${over ? ' over' : ''}" role="img" aria-label="${goal > 0 ? pct + '% celu' + (over ? ', cel przekroczony' : '') : 'brak celu'}"><i style="width:${pct}%"></i></div>`;
}
/* ---------- podsumowanie tygodnia (etap 3.4) ---------- */
const WK_DAYS = ['Pn','Wt','Śr','Cz','Pt','So','Nd'];
const DWK_KEY = 'dz.dtWeek';
const askKey = () => 'dz.dtAsk' + (FOLDER ? '.' + FOLDER.id : '');   // dzień, w którym na „Dziś trening?” padło „Nie” (tylko to urządzenie)
// pytanie, gdy ten dzień tygodnia był treningowy w co najmniej 3 z 4 ostatnich tygodni, a dziś jeszcze nic o tym nie wiadomo
function trainAsk(){
  const t = dietToday(), T = DIET.goalsT;
  if (!(T.k || T.b || T.w || T.t) || (DAYS[t] && typeof DAYS[t].tr === 'boolean') || isTrainDay(t) || LS.get(askKey(), '') === t) return false;
  return [7, 14, 21, 28].filter(n => isTrainDay(shiftKey(t, -n))).length >= 3;
}
// tydzień pon–nd zawierający dzień k: sumy z dni z wpisami (dni przyszłe pomijane), dzień „w celu” = kcal w granicach ±10% celu dnia
function dietWeek(k){
  const today = dietToday(), minK = dietMinKey(), idx = (keyToDate(k).getDay() + 6) % 7, mon = shiftKey(k, -idx);
  const days = [];
  for (let i = 0; i < 7; i++){
    const key = shiftKey(mon, i), future = key > today, old = key < minK;
    const n = (future || old) ? 0 : Object.values(dayOf(key).meals).flat().length;
    const tot = n ? dayTotals(key) : null, G = goalsFor(key);
    const st = !n ? 'empty' : key === today ? 'now' : !G.k ? 'nog' : Math.abs(tot.k - G.k) <= G.k * 0.1 + 1e-9 ? 'ok' : 'bad';   // dziś jeszcze trwa (E4-09)
    days.push({key, i, future, old, n, tot, G, st, tr:!future && isTrainDay(key)});
  }
  const used = days.filter(d => d.n && d.st !== 'now'), cnt = used.length, now = days.some(d => d.st === 'now');
  const avg = f => cnt ? used.reduce((a, d) => a + d.tot[f], 0) / cnt : null;
  const gAvg = f => { const g = used.filter(d => d.G[f] > 0); return g.length ? g.reduce((a, d) => a + d.G[f], 0) / g.length : null; };
  const goalDays = used.filter(d => d.st === 'ok' || d.st === 'bad');
  const last = days.filter(d => !d.future).pop();
  return {days, cnt, now, k:avg('k'), b:avg('b'), w:avg('w'), t:avg('t'), gk:gAvg('k'), gb:gAvg('b'), gw:gAvg('w'), gt:gAvg('t'),
    inGoal:used.filter(d => d.st === 'ok').length, goalN:goalDays.length, wDay:last ? last.key : null, dTrend:last ? wtTrend(last.key) : null};
}
const fmtL = ml => fmtN(Math.round(ml / 10) / 100);   // 1250 → „1,25”
function dietWaterCard(key){
  const wa = dayOf(key).wa || 0, wg = DIET.wg;
  return `<section class="card dt-water" aria-label="Woda"><div class="dt-wa-h"><b>Woda</b><button class="dt-wa-v num" data-act="dietWaterEdit" aria-label="Woda: ${fmtL(wa)}${wg ? ' z ' + fmtL(wg) : ''} litra. Stuknij, aby wpisać dokładną ilość">${fmtL(wa)}${wg ? ' / ' + fmtL(wg) : ''} l</button></div>
    ${wg ? dietBar(wa, wg, true) : ''}
    <div class="row"><button class="btn sm" data-act="waAdd" data-v="250">+250 ml</button><button class="btn sm" data-act="waAdd" data-v="500">+500 ml</button><button class="btn sm" data-act="waCustom">+ własna</button><button class="btn sm" data-act="waAdd" data-v="-250" aria-label="Odejmij 250 mililitrów" ${wa ? '' : 'disabled'}>−</button></div></section>`;
}
function dietSupCard(key){
  const L = supList(); if (!L.length) return '';
  const sp = dayOf(key).sp || {};
  return `<section class="card dt-sup" aria-label="Suplementy"><b class="dt-sup-h">Suplementy</b><div class="chips" role="group" aria-label="Suplementy wzięte tego dnia">${L.map(x => `<button class="chip" data-act="supTake" data-id="${esc(x.id)}" aria-pressed="${!!sp[x.id]}">${sp[x.id] ? '✓ ' : ''}${esc(x.n)}${x.d ? ' · ' + esc(x.d) : ''}</button>`).join('')}</div></section>`;
}
function dietWeekCard(sel){
  const today = dietToday(), W = dietWeek(sel), open = LS.get(DWK_KEY, false) === true;
  const line = !W.cnt ? (W.now ? 'Dziś w trakcie – policzę po zakończeniu dnia' : 'Brak wpisów w tym tygodniu') : `Śr. ${fmtG(W.k)} kcal${W.goalN ? ` · ${W.inGoal}/${W.goalN} ${W.goalN === 1 ? 'dzień' : 'dni'} w celu` : ''}`;
  let h = `<section class="card dt-wk" aria-label="Podsumowanie tygodnia"><button class="dt-wk-h" data-act="dietWk" aria-expanded="${open}"><span style="min-width:0"><b>Tydzień</b><span class="sm num">${esc(line)}</span></span>${svg('chev', 'i s')}</button>`;
  if (open){
    const nm = {ok:'w celu', bad:'poza celem', nog:'bez celu kalorii', empty:'bez wpisów', now:'dzień w trakcie'};
    h += `<div class="dt-wk-b"><div class="dt-wk-d" role="group" aria-label="Dni tygodnia">${W.days.map(d => {
      const dd = keyToDate(d.key), lab = `${WK_DAYS[d.i]} ${dd.getDate()}.${dd.getMonth() + 1}: ${d.future ? (d.key > dietMaxKey() ? 'jeszcze nie było' : 'plan') : d.old ? 'dzień nie wczytany' : nm[d.st]}${d.tr ? ', trening' : ''}`;
      return `<button data-act="dietWkDay" data-d="${d.key}" ${d.key > dietMaxKey() || d.old ? 'disabled' : ''} class="${d.key === sel ? 'sel' : ''}" aria-label="${esc(lab)}"><span>${WK_DAYS[d.i]}</span><i class="dot ${d.n ? d.st : ''}"></i><i class="tr${d.tr ? '' : ' off'}"></i></button>`;
    }).join('')}</div>`;
    if (W.cnt){
      h += `<div class="dt-wk-m">${[['b', 'Białko'], ['w', 'Węgle'], ['t', 'Tłuszcz']].map(([f, n]) => `<div class="dt-m"><div class="t"><span>${n} śr.</span><b class="num">${fmtN(r1(W[f]))}${W['g' + f] ? ' / ' + fmtG(W['g' + f]) : ''} g</b></div></div>`).join('')}</div>`;
    } else h += `<p class="dt-wk-w">${W.now ? 'Dzisiejszy dzień wejdzie do średniej po jego zakończeniu.' : 'Dodaj wpisy, a zobaczysz tu średnie z dni z jedzeniem.'}</p>`;
    if (W.dTrend != null) h += `<p class="dt-wk-w num">Waga (średnia 7 dni): ${W.dTrend === 0 ? 'bez zmian' : fmtKg(r1(W.dTrend)) + ' kg w tym tygodniu'}</p>`;
    else if (W.wDay && (wt7(W.wDay).length || wt7(shiftKey(W.wDay, -7)).length))   // pomiary są, ale za mało na zmianę (E4-11); bez pomiarów milczymy
      h += `<p class="dt-wk-w num">Waga: zmianę pokażę od ${WT_TREND_MIN} pomiarów w każdym z dwóch tygodni – ${wtMissTxt(W.wDay, W.wDay === today ? undefined : ['tego tygodnia', 'poprzedniego'])}.</p>`;
    h += '</div>';
  }
  return h + '</section>';
}

function vDiet(){
  const key = dietKey(), today = dietToday(), tot = dayTotals(key), G = goalsFor(key), hasGoal = !!(G.k || G.b || G.w || G.t);
  const fut = key > today;
  const lbl = key === today ? 'Dziś' : key === shiftKey(today, -1) ? 'Wczoraj' : key === shiftKey(today, 1) ? 'Jutro' : fmtDate(keyToDate(key).toISOString(), {weekday:'long'});
  let h = `<div class="wrap stack dt-view">
    <div class="dt-bar"><button class="iconbtn" data-act="dietDay" data-d="-1" aria-label="Dzień wcześniej" ${key <= dietMinKey() ? 'disabled' : ''}>${svg('back')}</button>
      <div class="dt-mid"><button class="dt-date" data-act="dietToday" aria-label="${esc(lbl)}, ${esc(fmtDate(keyToDate(key).toISOString(), {day:'numeric', month:'long', year:'numeric'}))}. Wróć do dziś"><b>${esc(lbl)}</b><span>${esc(fmtDate(keyToDate(key).toISOString(), {day:'numeric', month:'long'}))}</span></button>
      ${(() => { const man = DAYS[key] && typeof DAYS[key].tr === 'boolean', tr = isTrainDay(key); return `<button class="dt-tr${man ? ' man' : ''}" data-act="dietTr" aria-label="${tr ? 'Dzień treningowy' : 'Dzień odpoczynku'}, ${man ? 'ustawiony ręcznie' : 'wykryty automatycznie'}. Stuknij, aby zmienić">${tr ? 'Trening' : 'Odpoczynek'}</button>`; })()}</div>
      <button class="iconbtn" data-act="dietDay" data-d="1" aria-label="Dzień później" ${key >= dietMaxKey() ? 'disabled' : ''}>${svg('chev')}</button></div>`;
  const over = G.k && tot.k > G.k;
  if (key === today && trainAsk()) h += `<section class="card dt-ask" aria-label="Dziś trening?"><b>Dziś trening?</b><button class="btn sm primary" data-act="dietAsk" data-v="1">Tak</button><button class="btn sm" data-act="dietAsk" data-v="0">Nie</button></section>`;
  h += `<section class="card dt-sum" aria-label="Podsumowanie dnia"><div class="dt-kc"><div><span class="big num">${fmtG(tot.k)}</span> <span class="of num">${G.k ? '/ ' + fmtG(G.k) + ' ' : ''}kcal</span></div>
      ${G.k ? `<span class="small ${over ? 'dt-warn' : 'muted'} num">${over ? 'ponad celem o ' + fmtG(tot.k - G.k) : 'zostało ' + fmtG(G.k - tot.k)}</span>` : ''}</div>
    ${G.k ? dietBar(tot.k, G.k) : ''}
    <div class="dt-macros">${[['b', 'Białko'], ['w', 'Węgle'], ['t', 'Tłuszcz']].map(([f, nm]) => `<div class="dt-m"><div class="t"><span>${nm}</span><b class="num${G[f] && tot[f] > G[f] ? ' dt-warn' : ''}">${fmtG(tot[f])}${G[f] ? ' / ' + fmtG(G[f]) : ''} g</b></div>${G[f] ? dietBar(tot[f], G[f], true) : ''}${f === 'b' && G.b && tot.b < G.b ? `<span class="muted small num dt-left">zostało ${fmtG(Math.round(G.b - tot.b))} g</span>` : ''}</div>`).join('')}</div>
    ${hasGoal ? '' : `<div class="row"><span class="muted small" style="flex:1;min-width:0">Ustaw dzienne cele, żeby widzieć postęp.</span><button class="btn sm" data-act="dietGoals">Ustaw cel</button></div>`}</section>`;
  if (fut) h += `<p class="note" style="margin:0">Dzień w przyszłości: wpisy to plan. Do podsumowania tygodnia wejdą, gdy ten dzień nadejdzie.</p>`;
  const prev = shiftKey(key, -1), dm = dayOf(key).meals, orphan = Object.keys(dm).filter(m => dm[m].length && !MEALS.some(x => x[0] === m)).map(m => [m, 'Inny posiłek']);
  for (const [m, nm] of [...MEALS, ...orphan]){
    const list = dm[m] || [], s = sumOf(list), known = MEALS.some(x => x[0] === m);
    h += `<section class="dt-meal" aria-label="${esc(nm)}"><div class="dt-meal-h"><h2>${esc(nm)}</h2><span class="s num">${list.length ? `<span>${fmtG(s.k)} kcal</span> <span>B ${fmtG(s.b)} · W ${fmtG(s.w)} · T ${fmtG(s.t)}</span>` : ''}</span>${list.length ? `<button class="dt-more" data-act="dietMealMenu" data-meal="${m}" aria-label="Menu posiłku: ${esc(nm)}">⋯</button>` : ''}</div>
      ${list.map(e => `<div class="sw"><button class="sw-del" data-act="dietEntDel" data-meal="${m}" data-id="${esc(e.id)}" tabindex="-1" aria-hidden="true">${svg('trash','i s')}Usuń</button><button class="dt-ent sw-in" data-act="dietEntry" data-meal="${m}" data-id="${esc(e.id)}"><span><span class="n">${esc(e.n)}</span><span class="m num" style="display:block">${entryQty(e) ? esc(entryQty(e)) + ' · ' : ''}B ${fmtG(e.b)} · W ${fmtG(e.w)} · T ${fmtG(e.t)}</span></span><span class="k num">${fmtG(e.k)} kcal</span></button></div>`).join('')}
      ${!known ? '' : !list.length && prev >= dietMinKey() && (dayOf(prev).meals[m] || []).length
        ? `<div class="dt-add-r"><button class="dt-add" data-act="dietAdd" data-meal="${m}">${svg('plus', 'i s')}Dodaj</button><button class="dt-add" data-act="dietPrev" data-meal="${m}">${key === today ? 'Skopiuj z wczoraj' : 'Skopiuj z ' + shortDate(prev)}</button></div>`
        : `<button class="dt-add" data-act="dietAdd" data-meal="${m}">${svg('plus', 'i s')}Dodaj</button>`}</section>`;
  }
  h += dietWeekCard(key) + (fut ? '' : dietWaterCard(key) + dietSupCard(key));
  h += `<div class="row" style="justify-content:center;flex-wrap:wrap">${Object.values(dm).some(l => l.length) ? '<button class="btn ghost sm" data-act="dietCopyDay">Kopiuj dzień</button>' : ''}<button class="btn ghost sm" data-act="dietMeals">Posiłki</button><button class="btn ghost sm" data-act="dietGoals">Cele</button><button class="btn ghost sm" data-act="dietSup">Suplementy</button></div></div>`;
  return h;
}
const entryUnit = e => { if (e.u) return e.u; const p = e.pid ? prodOf(e.pid) : null; return p ? p.u : 'g'; };
// „3 × 1 jajko M (150 g)” dla wpisu w sztukach, „150 g” dla wpisu w gramach
const entryQty = e => e.q ? `${fmtN(e.q)} × ${e.po || '1 porcja'} (${fmtN(e.g)} ${entryUnit(e)})` : e.g ? `${fmtN(e.g)} ${entryUnit(e)}` : '';

/* ---------- arkusze ---------- */
const prodRow = (p, src) => `<button class="dt-ent" data-act="dietPick" data-id="${esc(p.id)}"><span><span class="n">${p.star ? `<span class="dt-star" aria-label="Ulubiony">${svg('star', 'i s')}</span> ` : ''}${esc(p.n)}</span>${p.brand ? `<span class="m" style="display:block">${esc(p.brand)}</span>` : ''}
    <span class="m num" style="display:block">${fmtN(p.k)} kcal · B ${fmtN(p.b)} · na 100 ${p.u}</span></span>${svg('chev', 'i s chev')}</button>`;
const tplRow = t => { const m = sumOf(t.items), n = t.items.length; return `<button class="dt-ent" data-act="tplOpen" data-id="${esc(t.id)}"><span><span class="n">${esc(t.n)}</span><span class="m num" style="display:block">${n} ${pl(n, 'składnik', 'składniki', 'składników')} · B ${fmtG(m.b)} g</span></span><span class="k num">${fmtG(m.k)} kcal</span></button>`; };
function fillDietList(){
  const s = topSheet(), el = $('#dt-list'); if (!s || s.type !== 'dietAdd' || !el) return;
  const words = norm(s.q || '').split(/\s+/).filter(Boolean);
  let h = '', tplH = '';
  if (s.tab === 'g'){   // zakładka „Gotowe”: lista gotowych posiłków (najczęściej / ostatnio używane), filtrowana po nazwie
    const list = tplList().filter(t => words.every(w => norm(t.n).includes(w)));
    el.innerHTML = list.length ? `<div class="exlist">${list.map(tplRow).join('')}</div>` : `<p class="muted" style="margin:0">${Object.keys(DIET.tpl).length ? 'Nic nie znaleziono.' : 'Nie masz jeszcze gotowych posiłków. Zapisz posiłek z menu „⋯” przy jego nazwie albo stuknij „Nowy gotowy posiłek”.'}</p>`;
    return;
  }
  if (words.length && !s.toTpl){ const m = tplList().filter(t => words.every(w => norm(t.n).includes(w))).slice(0, 10); if (m.length) tplH = `<h3 class="h3">Gotowe</h3><div class="exlist">${m.map(tplRow).join('')}</div>`; }
  if (!words.length){
    const list = DIET.mine.slice().sort(mineSort).slice(0, 60);
    h = list.length ? `<h3 class="h3">Moje produkty</h3><div class="exlist">${list.map(p => prodRow(p)).join('')}</div>` : '<p class="muted" style="margin:0">Wyszukaj produkt, żeby go dodać. Dodane produkty pojawią się tutaj.</p>';
  } else {
    const ok = t => words.every(w => t.includes(w));
    const mine = DIET.mine.filter(p => ok(norm(p.n + ' ' + p.brand))).sort(mineSort).slice(0, 30);
    const ids = new Set(DIET.mine.flatMap(p => [p.id, p.ean].filter(Boolean)));
    const gen = FOODS.filter(f => !ids.has(f.id) && ok(f.q)).slice(0, 30 - mine.length);
    const key = words.join(' '), shl = (sharedCache.get(key) || []).filter(p => !ids.has(p.id) && ok(norm(p.n + ' ' + p.brand))).slice(0, 20), busy = SH.busy && SH.key === key;
    if (mine.length) h += `<h3 class="h3">Moje produkty</h3><div class="exlist">${mine.map(p => prodRow(p)).join('')}</div>`;
    if (gen.length) h += `<h3 class="h3">Baza ogólna</h3><div class="exlist">${gen.map(f => prodRow({...f, brand:'', star:false})).join('')}</div>`;
    if (shl.length) h += `<h3 class="h3">Baza wspólna</h3><div class="exlist">${shl.map(p => prodRow(p)).join('')}</div>`;
    if (!h && !tplH && !busy) h = `<p class="muted" style="margin:0">Nic nie znaleziono. Możesz dodać „Nowy produkt”${s.toTpl ? '' : ', „Szybki wpis” albo zeskanować kod'}.</p>`;
    if (busy) h += '<p class="muted small" style="margin:0">Szukam we wspólnej bazie…</p>';
  }
  el.innerHTML = tplH + h;
  // przy otwartej klawiaturze i znalezionych wynikach chowamy przyciski i zakładki nad listą (klasa działa tylko z .kb)
  $('#sheet').classList.toggle('dt-typing', !!words.length && !!el.querySelector('[data-act="dietPick"],[data-act="tplOpen"]'));
}
const round2 = v => Math.round(v * 100) / 100;
// s.g = gramy (ml) całego wpisu w obu trybach; w trybie sztuk s.q = liczba sztuk, a s.g = s.q × porcja
function qtyMacro(s){
  const g = s.g;
  if (!(g >= 1)) return null;
  const e = s.entry;
  if (!e) return macroFor(s.base, g);
  if (g === e.g) return {k:e.k, b:e.b, w:e.w, t:e.t};   // ilość bez zmian: liczby wpisu zostają (np. po mnożniku gotowego posiłku)
  // wpis z wartościami na 100 liczy z nich (E4-07); starsze wpisy – jak dotąd, z zaokrąglonych liczb wpisu
  return e.p100 ? macroFor(e.p100, g) : {k:r1(e.k * g / e.g), b:r1(e.b * g / e.g), w:r1(e.w * g / e.g), t:r1(e.t * g / e.g)};
}
const QTY_CHIPS = [50, 100, 150, 200];   // etap 4.1: szybkie ilości w g/ml
// etap 4.2: ostatnia ilość tego produktu z wczytanych dni (najpóźniejszy dzień, w nim największe o) → {g, q, pg} albo null
function lastQty(pid){
  let best = null, bk = '';
  for (const [k, d] of Object.entries(DAYS)) for (const list of Object.values(d.meals || {})) for (const e of list)
    if (e.pid === pid && e.g > 0 && (!best || k > bk || (k === bk && e.o > best.o))){ best = e; bk = k; }
  return best ? {g:best.g, q:best.q || null, pg:best.pg || null} : null;
}
function qtyOut(s){
  $$('#dq-chips .chip').forEach(b => b.setAttribute('aria-pressed', String(+b.dataset.v === s.g)));
  const lh = $('#dq-last'); if (lh) lh.hidden = !(s.last && s.g === s.last.g && s.mode === s.last.mode);
  const m = qtyMacro(s), el = $('#dq-out'); if (!el) return;
  el.innerHTML = m ? `<div><b class="num">${fmtN(m.k)}</b><span>kcal</span></div><div><b class="num">${fmtN(m.b)}</b><span>Białko</span></div><div><b class="num">${fmtN(m.w)}</b><span>Węgle</span></div><div><b class="num">${fmtN(m.t)}</b><span>Tłuszcz</span></div>`
    : `<p class="muted small" style="grid-column:1/-1;margin:0">${s.mode === 'q' ? 'Podaj liczbę sztuk (razem od 1 do 5000 ' + s.base.u + ').' : 'Podaj ilość od 1 do 5000.'}</p>`;
  const pv = $('#dq-prev'); if (pv) pv.textContent = s.q > 0 ? `${fmtN(s.q)} × ${s.base.po || '1 porcja'} = ${fmtN(s.g)} ${s.base.u}` : '';
}
// produkt użyty w arkuszu ilości: w trybie edycji wartości z wpisu (historia się nie zmienia), inaczej aktualne wartości produktu
function qtyBase(s){
  const e = s.entry;
  if (e){
    const live = e.pid ? prodOf(e.pid) : null;
    const v = e.p100 || {k:e.k * 100 / e.g, b:e.b * 100 / e.g, w:e.w * 100 / e.g, t:e.t * 100 / e.g};
    return {n:e.n, u:entryUnit(e), k:v.k, b:v.b, w:v.w, t:v.t, brand:'', pg:e.pg || (live && live.pg) || null, po:e.po || (live && live.po) || ''};
  }
  return prodOf(s.pid);
}
const focusSearch = () => { const i = $('#dt-q'); if (i) i.focus({preventScroll:true}); };   // wołać w obsłudze stuknięcia – inaczej iPhone nie pokaże klawiatury
// po dodaniu: z powrotem na listę tego samego posiłku (E4-14); po skanie zamiast szukania proponujemy następny skan
function backToAdd(meal, day, name, scan){   // potwierdzenie „Dodano” pokazuje sam arkusz (bez dymka, który zasłaniałby listę)
  const under = sheets.slice().reverse().find(x => x.type === 'dietAdd' && !x.toTpl);
  clearSheets(); render(); openSheet({type:'dietAdd', meal, day, q:'', tab:under && under.tab, done:{n:name, scan:!!scan}});
  if (!scan) focusSearch();
}
function dietDoneLine(s){
  const list = dayOf(s.day).meals[s.meal] || [];
  return `<p class="dt-done" role="status">✓ Dodano: ${esc(s.done.n)} · ${esc(mealName(s.meal))}: ${fmtG(sumOf(list).k)} kcal</p>`;
}
// po dodaniu „Gotowe” stoi w nagłówku (zamiast X): jest widoczne także przy otwartej klawiaturze i nie zabiera miejsca liście
SHEETS.dietAdd = s => (s.done ? `<div class="sheet-h"><h2>${esc('Dodaj: ' + mealName(s.meal))}</h2><button class="btn" data-act="dietDone">Gotowe</button></div>` + dietDoneLine(s)
    : sheetHead(s.toTpl ? 'Dodaj składnik' : 'Dodaj: ' + mealName(s.meal))) +
  (s.toTpl ? '' : `<div class="seg tp-seg" role="group" aria-label="Rodzaj"><button data-act="dtTab" data-v="p" aria-pressed="${s.tab !== 'g'}">Produkty</button><button data-act="dtTab" data-v="g" aria-pressed="${s.tab === 'g'}">Gotowe</button></div>`) + `
  <div class="search">${svg('search')}<input class="input" id="dt-q" type="search" data-bind="dietq" placeholder="${s.tab === 'g' ? 'Szukaj gotowego posiłku' : 'Szukaj produktu'}" value="${esc(s.q || '')}" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="${s.tab === 'g' ? 'Szukaj gotowego posiłku' : 'Szukaj produktu'}"></div>
  ${s.tab === 'g' ? '<div class="row"><button class="btn primary" data-act="tplNew">Nowy gotowy posiłek</button></div>'
    : s.toTpl ? '<div class="row dt-acts"><button class="btn" data-act="dietNewProd">Nowy produkt</button></div>'
    : `<div class="row dt-acts"><button class="btn primary" data-act="dietScan" data-meal="${s.meal}">${svg('camera', 'i s')}Skanuj</button><button class="btn" data-act="dietQuick" data-meal="${s.meal}">Szybki wpis</button><button class="btn" data-act="dietNewProd" data-meal="${s.meal}">Nowy produkt</button></div>`}
  <div id="dt-list" class="stack"></div>` + (s.done && s.done.scan ? `<div class="sheet-f"><button class="btn primary" data-act="dietScan" data-meal="${s.meal}">Skanuj następny</button></div>` : '');
SHEETS.dietScan = s => sheetHead('Skanuj kod kreskowy') + `
  <div class="scan-box"><video id="scan-v" playsinline muted></video><div class="scan-aim" aria-hidden="true"></div></div>
  <p class="muted small" id="scan-st" role="status" aria-live="polite" style="margin:0;min-height:1.4em"></p>
  <div class="field"><label class="lbl" for="scan-ean">Albo wpisz cyfry kodu</label>
    <div class="row" style="flex-wrap:nowrap"><input class="input" id="scan-ean" inputmode="numeric" maxlength="14" data-bind="scanean" value="${esc(s.ean || '')}" placeholder="np. 5900000000000" autocomplete="off" aria-label="Cyfry kodu kreskowego"><button class="btn" data-act="scanGo" style="flex:none">Szukaj</button></div></div>
  <p class="note">Dane produktów: Open Food Facts (ODbL).</p>`;
SHEETS.dietQty = s => {
  const p = s.base = qtyBase(s), live = s.pid ? prodOf(s.pid) : null, mine = s.pid && inMine(s.pid) && DIET.mine.find(x => x.id === s.pid);
  const pc = !!p.pg, qm = pc && s.mode === 'q';
  const per = s.entry ? `Wartości z wpisu, na 100 ${p.u}` : `Na 100 ${p.u}`;
  const field = qm
    ? `<div class="field"><label class="lbl" for="dq-q">Liczba sztuk</label>
        <div class="row" style="flex-wrap:nowrap"><button class="iconbtn" data-act="dqQ" data-d="-1" aria-label="Mniej">${svg('minus')}</button>
        <input class="input" id="dq-q" inputmode="decimal" data-bind="dqq" value="${esc(s.q != null ? fmtN(s.q) : '')}" style="text-align:center;font-weight:700" autocomplete="off" aria-label="Liczba sztuk, można wpisać ułamek">
        <button class="iconbtn" data-act="dqQ" data-d="1" aria-label="Więcej">${svg('plus')}</button></div>
        <p class="muted small num" id="dq-prev" aria-live="polite" style="margin:0;min-height:1.4em"></p>
        <p class="muted small" id="dq-last" style="margin:0" hidden>Jak ostatnio</p></div>`
    : `<div class="field"><label class="lbl" for="dq-g">Ilość (${p.u})</label>
        <div class="row" style="flex-wrap:nowrap"><input class="input" id="dq-g" inputmode="decimal" data-bind="dqg" value="${esc(s.g != null ? fmtN(s.g) : '')}" autocomplete="off" aria-label="Ilość w ${p.u === 'ml' ? 'mililitrach' : 'gramach'}">
        ${pc ? `<button class="btn" data-act="dqPortion" style="flex:none">${esc(p.po || '1 porcja')} · ${fmtN(p.pg)} ${p.u}</button>` : ''}</div>
        <div class="chips" id="dq-chips" role="group" aria-label="Szybka ilość">${QTY_CHIPS.map(v => `<button class="chip" data-act="dqChip" data-v="${v}" aria-pressed="${s.g === v}">${v} ${p.u}</button>`).join('')}</div>
        <p class="muted small" id="dq-last" style="margin:0" hidden>Jak ostatnio</p></div>`;
  return sheetHead(s.toTpl ? (s.entry ? 'Edytuj składnik' : 'Dodaj do zestawu') : s.entry ? 'Edytuj wpis' : 'Dodaj do: ' + mealName(s.meal)) + `
    <div><h2 class="ex-title" style="font-size:24px">${esc(p.n)}</h2>${p.brand ? `<p class="muted small" style="margin:2px 0 0">${esc(p.brand)}</p>` : ''}
      <p class="muted small num" style="margin:6px 0 0">${per}: ${fmtN(r1(p.k))} kcal · B ${fmtN(r1(p.b))} · W ${fmtN(r1(p.w))} · T ${fmtN(r1(p.t))}</p>
      ${pc ? `<p class="muted small num" style="margin:2px 0 0">Porcja: ${esc(p.po || '1 porcja')} · ${fmtN(p.pg)} ${p.u}</p>` : ''}
      ${dryHint(live) ? `<p class="note" style="margin:8px 0 0">${DRY_TXT}</p>` : ''}
      ${srcLabel(live) ? `<p class="muted small dq-src" style="margin:6px 0 0">${srcHTML(live)}</p>` : ''}
      ${live && storeEan(live.ean) ? '<p class="muted small" style="margin:6px 0 0">Kod sklepowy – produkt zostaje tylko w „Moich produktach”.</p>' : ''}
      ${live && live.src === 'scan' && sumWarn(p) ? `<p class="small dq-warn" role="status">Wartości się nie sumują – sprawdź etykietę.${sharedOn() && sharedHeld(live) ? ' Do wspólnej bazy trafią dopiero po zapisaniu ich w „Edytuj produkt”.' : ''}</p>` : ''}</div>
    ${(h => `<div id="dq-fix" class="stack"${h ? '' : ' hidden'}>${h}</div>`)(dqCards(s))}
    ${live && live.pk > 0 ? `<button class="btn" data-act="dqPack" style="width:100%">Całe opakowanie · ${fmtN(live.pk)} ${p.u}</button>` : ''}
    ${pc ? `<div class="field"><span class="lbl">Jednostka</span><div class="seg dt-unit" role="group" aria-label="Jednostka ilości"><button data-act="dqMode" data-m="q" aria-pressed="${qm}">szt.</button><button data-act="dqMode" data-m="g" aria-pressed="${!qm}">${p.u}</button></div></div>` : ''}
    ${field}
    ${s.toTpl ? '' : `<div class="field"><span class="lbl">Posiłek</span><div class="chips" role="group" aria-label="Posiłek">${MEALS.map(([m, nm]) => `<button class="chip" data-act="dqMeal" data-meal="${m}" aria-pressed="${m === s.meal}">${esc(nm)}</button>`).join('')}</div></div>`}
    <div class="dt-out" id="dq-out" aria-live="polite"></div>
    ${live ? `<div class="row"><button class="btn sm" data-act="dqStar" aria-pressed="${!!(mine && mine.star)}">${svg('star', 'i s')}${mine && mine.star ? 'Ulubiony' : 'Dodaj gwiazdkę'}</button><button class="btn sm" data-act="dqEditProd">Edytuj produkt</button></div>` : ''}
    <div class="sheet-f">${s.entry && !s.toTpl ? '<button class="btn danger" data-act="dqDelete" style="flex:none">Usuń</button>' : ''}<button class="btn primary" data-act="dqSave">${s.entry ? 'Zapisz' : 'Dodaj'}</button></div>`;
};
SHEETS.dietQuick = s => {
  const f = s.f, fld = (k, lbl, ph) => `<div class="field"><label class="lbl" for="dk-${k}">${lbl}</label><input class="input" id="dk-${k}" inputmode="decimal" data-bind="df" data-f="${k}" value="${esc(f[k])}" placeholder="${ph}" autocomplete="off"></div>`;
  return sheetHead(s.entryId ? 'Edytuj wpis' : 'Szybki wpis: ' + mealName(s.meal)) + `
    <div class="field"><label class="lbl" for="dk-n">Nazwa (opcjonalnie)</label><input class="input" id="dk-n" maxlength="80" data-bind="df" data-f="n" value="${esc(f.n)}" placeholder="Szybki wpis" autocomplete="off"></div>
    ${fld('k', 'Kalorie (kcal)', 'np. 350')}
    <div class="row" style="align-items:flex-start;flex-wrap:nowrap"><div style="flex:1;min-width:0">${fld('b', 'Białko (g)', '0')}</div><div style="flex:1;min-width:0">${fld('w', 'Węgle (g)', '0')}</div><div style="flex:1;min-width:0">${fld('t', 'Tłuszcz (g)', '0')}</div></div>
    <p class="note">Puste kalorie przy wpisanych makro policzę jako B×4 + W×4 + T×9.</p>
    ${s.err ? `<p role="alert" style="margin:0;color:var(--bad);font-weight:600">${esc(s.err)}</p>` : ''}
    <div class="sheet-f">${s.entryId ? '<button class="btn danger" data-act="dkDelete" style="flex:none">Usuń</button>' : ''}<button class="btn primary" data-act="dkSave">${s.entryId ? 'Zapisz' : 'Dodaj'}</button></div>`;
};
SHEETS.dietProd = s => {
  const f = s.f, fld = (k, lbl, ph = '0') => `<div class="field" style="flex:1;min-width:0"><label class="lbl" for="dp-${k}">${lbl}</label><input class="input" id="dp-${k}" inputmode="decimal" data-bind="dp" data-f="${k}" value="${esc(f[k])}" placeholder="${ph}" autocomplete="off"></div>`;
  return sheetHead(s.id ? 'Edytuj produkt' : 'Nowy produkt') + `
    ${s.scanNote ? `<p class="note" role="status" style="margin:0">${esc(s.scanNote)}</p>` : ''}
    ${s.off || s.fx ? `<p class="muted small" style="margin:0">${s.off ? 'Dane: Open Food Facts (ODbL)' : 'Wspólna baza'}${s.fx ? ', poprawione przez użytkowników' : ''}</p>` : ''}
    ${sharedOn() && s.id && sharedHeld(prodOf(s.id)) ? '<p class="note" style="margin:0">Po zapisaniu produkt z tymi wartościami trafi do wspólnej bazy – porównaj je z etykietą.</p>' : ''}
    <div class="field"><label class="lbl" for="dp-n">Nazwa</label><input class="input" id="dp-n" maxlength="80" data-bind="dp" data-f="n" value="${esc(f.n)}" placeholder="np. Skyr naturalny" autocomplete="off"></div>
    <div class="field"><label class="lbl" for="dp-brand">Marka (opcjonalnie)</label><input class="input" id="dp-brand" maxlength="60" data-bind="dp" data-f="brand" value="${esc(f.brand)}" autocomplete="off"></div>
    <div class="field"><span class="lbl">Wartości są na 100</span><div class="seg" role="group"><button data-act="dpUnit" data-u="g" aria-pressed="${f.u !== 'ml'}">gramów</button><button data-act="dpUnit" data-u="ml" aria-pressed="${f.u === 'ml'}">mililitrów</button></div></div>
    <div class="row" style="flex-wrap:nowrap;align-items:flex-start">${fld('k', 'Kcal', '0')}${fld('b', 'Białko (g)')}</div>
    <div class="row" style="flex-wrap:nowrap;align-items:flex-start">${fld('w', 'Węgle (g)')}${fld('t', 'Tłuszcz (g)')}${fld('f', 'Błonnik (g)')}</div>
    <p class="note">Węglowodany bez błonnika – tak jak na polskich etykietach.</p>
    <p class="note" id="dp-dry" role="status"></p>
    <div class="row" style="flex-wrap:nowrap;align-items:flex-start">${fld('pg', 'Porcja (g/ml)', 'opcjonalnie')}<div class="field" style="flex:1.6;min-width:0"><label class="lbl" for="dp-po">Opis porcji</label><input class="input" id="dp-po" maxlength="40" data-bind="dp" data-f="po" value="${esc(f.po)}" placeholder="np. 1 jajko M" autocomplete="off"></div></div>
    <div class="row" style="flex-wrap:nowrap;align-items:flex-start">${fld('pk', 'Opakowanie (g/ml)', 'opcjonalnie')}<p class="note" style="flex:1.6;min-width:0;margin:22px 0 0">Z etykiety; po skanie wpisuje się sama z Open Food Facts. Daje przycisk „Całe opakowanie”.</p></div>
    <p class="small" id="dp-warn" role="status" style="margin:0;color:var(--warn);font-weight:600"></p>
    ${s.fixEan && sharedOn() && FOLDER ? `<label class="toggle"><input type="checkbox" id="dp-rep" data-bind="dpRep" ${s.rep === true ? 'checked' : ''}>Zgłoś poprawkę do wspólnej bazy</label>
    <p class="muted small" style="margin:0">Sprawdzi ją właściciel aplikacji. Do tego czasu poprawka działa tylko u Ciebie. Porcja zostaje tylko u Ciebie.</p>` : ''}
    ${s.err ? `<p role="alert" style="margin:0;color:var(--bad);font-weight:600">${esc(s.err)}</p>` : ''}
    ${s.id && inMine(s.id) ? '<div class="row"><button class="btn danger sm" data-act="dpDelete">Usuń z moich produktów</button></div>' : ''}
    <div class="sheet-f"><button class="btn primary" data-act="dpSave">Zapisz produkt</button></div>`;
};
SHEETS.reports = () => {
  let h = sheetHead('Zgłoszenia poprawek');
  if (REP.busy) return h + '<p class="muted">Wczytuję…</p>';
  if (REP.err) return h + `<p role="alert" style="color:var(--bad);font-weight:600">${esc(REP.err)}</p><div class="row"><button class="btn sm" data-act="repReload">Spróbuj ponownie</button></div>`;
  if (!REP.items.length) return h + '<p class="muted">Brak zgłoszeń do sprawdzenia.</p>';
  return h + `<p class="note">Pogrubione wartości różnią się od wspólnej bazy. „Zatwierdź” zmienia produkt dla wszystkich (porcja zostaje bez zmian).</p>`
    + REP.items.map(repCard).join('') + (REP.items.length >= 50 ? '<p class="note">Pokazano 50 najstarszych – po ich sprawdzeniu pojawią się kolejne.</p>' : '');
};
SHEETS.dietMeals = s => {
  const n = DIET.meals.length;
  const row = (m, i) => `<div class="row" style="flex-wrap:nowrap;gap:6px"><input class="input" style="flex:1;min-width:0" maxlength="${MEAL_NAME_MAX}" data-bind="dmName" data-id="${m.id}" value="${esc(m.n)}" aria-label="Nazwa posiłku ${i + 1}" autocomplete="off">
    <button class="iconbtn" data-act="dmMove" data-id="${m.id}" data-d="-1" aria-label="Przesuń wyżej" ${i === 0 ? 'disabled' : ''}><span style="display:inline-flex;transform:rotate(-90deg)">${svg('chev')}</span></button>
    <button class="iconbtn" data-act="dmMove" data-id="${m.id}" data-d="1" aria-label="Przesuń niżej" ${i === n - 1 ? 'disabled' : ''}><span style="display:inline-flex;transform:rotate(90deg)">${svg('chev')}</span></button>
    <button class="iconbtn" data-act="dmDel" data-id="${m.id}" aria-label="Usuń posiłek ${esc(m.n)}" ${n <= 1 ? 'disabled' : ''}>${svg('x')}</button></div>`;
  return sheetHead('Posiłki') + `<p class="note">Nazwy, kolejność i liczba posiłków w ciągu dnia (do ${MEAL_MAX}). Usunięcie posiłku nie kasuje wpisów, które w nim zapisałeś – pozostają w starych dniach w sekcji „Inny posiłek”.</p>
    <div class="stack" id="dm-list">${DIET.meals.map(row).join('')}</div>
    ${n < MEAL_MAX ? `<div class="field"><label class="lbl" for="dm-new">Nowy posiłek</label><div class="row" style="flex-wrap:nowrap"><input class="input" style="flex:1;min-width:0" id="dm-new" maxlength="${MEAL_NAME_MAX}" placeholder="np. Drugie śniadanie" autocomplete="off"><button class="btn" data-act="dmAdd">Dodaj</button></div></div>` : '<p class="note">Osiągnięto największą liczbę posiłków.</p>'}
    ${s.err ? `<p role="alert" style="margin:0;color:var(--bad);font-weight:600">${esc(s.err)}</p>` : ''}`;
};
SHEETS.dietWater = s => sheetHead(s.add ? 'Dodaj wodę' : 'Woda') + `<div class="field"><label class="lbl" for="dw-v">${s.add ? 'Ile dodać (ml)' : 'Ilość wypitej wody (ml)'}</label><input class="input" id="dw-v" inputmode="numeric" value="${esc(s.v)}" placeholder="0" autocomplete="off"></div>
  <p class="note">Napoje dodane jako produkty nie liczą się do wody.</p>${errLine(s)}
  <div class="sheet-f"><button class="btn primary" data-act="dwSave">Zapisz</button></div>`;
SHEETS.dietSup = s => {
  const L = supList(), n = L.length;
  const row = (x, i) => `<div class="row" style="flex-wrap:nowrap;gap:6px"><input class="input" style="flex:1.4;min-width:0" maxlength="${SUP_N}" data-bind="supName" data-id="${esc(x.id)}" value="${esc(x.n)}" aria-label="Nazwa suplementu ${i + 1}" autocomplete="off">
    <input class="input" style="flex:1;min-width:0" maxlength="${SUP_D}" data-bind="supDose" data-id="${esc(x.id)}" value="${esc(x.d)}" placeholder="dawka" aria-label="Dawka suplementu ${i + 1}" autocomplete="off">
    <button class="iconbtn" data-act="supMove" data-id="${esc(x.id)}" data-d="-1" aria-label="Przesuń wyżej" ${i === 0 ? 'disabled' : ''}><span style="display:inline-flex;transform:rotate(-90deg)">${svg('chev')}</span></button>
    <button class="iconbtn" data-act="supMove" data-id="${esc(x.id)}" data-d="1" aria-label="Przesuń niżej" ${i === n - 1 ? 'disabled' : ''}><span style="display:inline-flex;transform:rotate(90deg)">${svg('chev')}</span></button>
    <button class="iconbtn" data-act="supDel" data-id="${esc(x.id)}" aria-label="Usuń suplement ${esc(x.n)}">${svg('x')}</button></div>`;
  return sheetHead('Suplementy') + `<p class="note">Lista na co dzień (do ${SUP_MAX}); na karcie „Suplementy” odhaczasz, co wziąłeś danego dnia. Suplementy nie mają kalorii – odżywka białkowa to produkt w bazie.</p>
    <div class="stack" id="sup-list">${L.map(row).join('')}</div>
    ${n < SUP_MAX ? `<div class="field"><label class="lbl" for="sup-new">Nowy suplement</label><div class="row" style="flex-wrap:nowrap"><input class="input" style="flex:1.4;min-width:0" id="sup-new" maxlength="${SUP_N}" placeholder="np. Kreatyna" autocomplete="off"><input class="input" style="flex:1;min-width:0" id="sup-newd" maxlength="${SUP_D}" placeholder="dawka, np. 5 g" autocomplete="off" aria-label="Dawka nowego suplementu"><button class="btn" data-act="supAdd">Dodaj</button></div></div>` : '<p class="note">Osiągnięto największą liczbę suplementów.</p>'}
    ${errLine(s)}`;
};
SHEETS.dietGoals = s => {
  const f = s.tab === 't' ? s.fT : s.f, tabs = [['n', 'Zwykły dzień'], ['t', 'Dzień treningowy']];
  const fld = (k, lbl) => `<div class="field"><label class="lbl" for="dg-${k}">${lbl}</label><input class="input" id="dg-${k}" inputmode="decimal" data-bind="dg" data-f="${k}" value="${esc(f[k])}" placeholder="–" autocomplete="off"></div>`;
  return sheetHead('Dzienne cele') + `<div class="chips" role="group" aria-label="Rodzaj dnia">${tabs.map(([v, l]) => `<button class="chip" data-act="dgTab" data-v="${v}" aria-pressed="${s.tab === v}">${l}</button>`).join('')}</div>
    ${s.tab === 't' ? `<div class="row" style="flex-wrap:nowrap;align-items:center"><span class="note" style="flex:1;min-width:0;margin:0">Puste pole = jak w zwykły dzień. Cele treningowe działają w dni z zapisanym treningiem (albo ustawione ręcznie na pasku daty). Wynik kalkulatora już zawiera treningi, uśrednione na cały tydzień.</span><button class="btn sm" data-act="dgCopy">Skopiuj ze zwykłego</button></div>` : ''}
    <button class="btn" data-act="dietCalc" style="width:100%">Oblicz z kalkulatora</button>
    ${fld('k', 'Kalorie (kcal)')}
    <div class="row" style="flex-wrap:nowrap;align-items:flex-start"><div style="flex:1;min-width:0">${fld('b', 'Białko (g)')}</div><div style="flex:1;min-width:0">${fld('w', 'Węgle (g)')}</div><div style="flex:1;min-width:0">${fld('t', 'Tłuszcz (g)')}</div></div>
    <p class="note num" id="dg-hint" aria-live="polite"></p>
    ${s.tab === 't' ? '' : `<div class="field"><label class="lbl" for="dg-wg">Woda (ml)</label><input class="input" id="dg-wg" inputmode="numeric" data-bind="dgw" value="${esc(s.wg)}" placeholder="–" autocomplete="off"><p class="note" style="margin:6px 0 0">Zwykle ok. 2,0 l (kobiety) – 2,5 l (mężczyźni) dziennie z napojów i jedzenia (EFSA 2010).</p></div>`}
    ${s.err ? `<p role="alert" style="margin:0;color:var(--bad);font-weight:600">${esc(s.err)}</p>` : ''}
    <div class="sheet-f"><button class="btn primary" data-act="dgSave">Zapisz cele</button></div>`;
};
function goalsHint(){
  const s = topSheet(), el = $('#dg-hint'); if (!s || s.type !== 'dietGoals' || !el) return;
  const f = s.tab === 't' ? s.fT : s.f, b = num(f.b) || 0, w = num(f.w) || 0, t = num(f.t) || 0, k = num(f.k);
  const kc = Math.round(4 * b + 4 * w + 9 * t);
  el.textContent = (b || w || t) ? `B×4 + W×4 + T×9 = ${fmtN(kc)} kcal` + (k && Math.abs(kc - k) > 0.1 * k ? ' – różni się od celu kalorii' : '') : 'Makro są opcjonalne. Przelicznik: B×4 + W×4 + T×9 kcal.';
}
function prodWarn(){
  const s = topSheet(); if (!s || s.type !== 'dietProd') return;
  const el = $('#dp-warn'), dry = $('#dp-dry');
  if (el){ const p = {k:num(s.f.k) || 0, b:num(s.f.b) || 0, w:num(s.f.w) || 0, t:num(s.f.t) || 0}; el.textContent = sumWarn(p) ? 'Wartości się nie sumują – sprawdź etykietę.' : ''; }
  if (dry){ dry.textContent = s.scan && dryHint({src:'scan', n:s.f.n}) ? DRY_TXT : ''; dry.hidden = !dry.textContent; }
}

