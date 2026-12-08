'use strict';
/* ====================== dane i narzędzia ====================== */
const EX = JSON.parse(document.getElementById('exdata').textContent);
const EXMAP = new Map(EX.map(e => [e.id, e]));
const GROUPS = ['Klatka piersiowa','Plecy','Barki','Biceps','Triceps','Czworogłowe uda','Dwugłowe uda','Pośladki i biodra','Łydki','Brzuch','Całe ciało','Cardio'];
const EQUIPS = ['Sztanga','Sztanga łamana','Hantle','Kettlebell','Wyciąg','Maszyna','Masa ciała','Guma','Inne'];
const DEF_SETTINGS = {restSet:90, restEx:120, autoRest:true, sound:true, askRir:true, bar:20, perWeek:3};
const TABS = [
  {id:'trening', label:'Trening', title:'Trening', icon:'<path d="M6.5 7v10M3.5 9.5v5M17.5 7v10M20.5 9.5v5M6.5 12h11"/>'},
  {id:'plany', label:'Plany', title:'Plany', icon:'<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 3.5h6v2H9zM9 10h6M9 14h6M9 18h3.5"/>'},
  {id:'cwiczenia', label:'Ćwiczenia', title:'Ćwiczenia', icon:'<path d="M5 4.5A1.5 1.5 0 0 1 6.5 3H19v15H6.5A1.5 1.5 0 0 0 5 19.5z"/><path d="M5 19.5A1.5 1.5 0 0 0 6.5 21H19v-3M9 7.5h6M9 11h4"/>'},
  {id:'historia', label:'Historia', title:'Historia', icon:'<path d="M4 4v16h16"/><path d="M8 15l3.5-4.5 3 2.5L20 7"/>'},
  {id:'dieta', label:'Dieta', title:'Dieta', icon:'<path d="M12 8c-1.3-1.4-3.2-1.7-4.7-.8C5 8.5 4.2 10.9 4.8 13.6c.5 2.7 2.3 6.4 4.4 6.4 1 0 1.5-.5 2.8-.5s1.8.5 2.8.5c2.1 0 3.9-3.7 4.4-6.4.6-2.7-.2-5.1-2.5-6.4-1.5-.9-3.4-.6-4.7.8z"/><path d="M12 8c0-1.8.8-3.2 2.4-4"/>'},
];
const ICON = {
  gear:'<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  x:'<path d="M6 6l12 12M18 6L6 18"/>', check:'<path d="M5 12.5l4.5 4.5L19 7.5"/>', chev:'<path d="M9 6l6 6-6 6"/>',
  share:'<path d="M12 15V4M8 7.5l4-4 4 4"/><path d="M7 11H6v9.5h12V11h-1"/>',
  star:'<path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9-5.2-2.8-5.2 2.8 1-5.9-4.3-4.1 5.9-.8z"/>',
  camera:'<path d="M4 8h3l1.6-2.5h6.8L17 8h3v11H4z"/><circle cx="12" cy="13" r="3.4"/>',
  back:'<path d="M15 6l-6 6 6 6"/>', down:'<path d="M6 9l6 6 6-6"/>', up:'<path d="M6 15l6-6 6 6"/>',
  plus:'<path d="M12 5v14M5 12h14"/>', minus:'<path d="M5 12h14"/>', edit:'<path d="M4 20h4L19 9l-4-4L4 16v4zM13.5 6.5l4 4"/>', trash:'<path d="M4 7h16M9 7V4h6v3M6.5 7l1 13h9l1-13"/>',
  search:'<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>', info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>',
  play:'<path d="M8 5.5v13l11-6.5z"/>', stop:'<rect x="6.5" y="6.5" width="11" height="11" rx="1.5"/>', more:'<circle cx="5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="19" cy="12" r="1.3"/>',
  min:'<path d="M6 9l6 6 6-6"/>', pause:'<path d="M8.5 5.5v13M15.5 5.5v13"/>', user:'<circle cx="12" cy="8" r="4"/><path d="M4.5 20.5c1.2-3.8 4-5.5 7.5-5.5s6.3 1.7 7.5 5.5"/>', yt:'<rect x="3" y="6" width="18" height="12" rx="3"/><path d="M10.5 9.5v5l4-2.5z"/>',
  snd:'<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/>', mute:'<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M16 9.5l5 5M21 9.5l-5 5"/>',
};
const svg = (k, cls='i') => `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICON[k] || k}</svg>`;
const $ = (s, r=document) => r.querySelector(s);
const $$ = (s, r=document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const uid = () => Math.random().toString(36).slice(2, 9) + Date.now().toString(36).slice(-5);
const clone = o => JSON.parse(JSON.stringify(o));
const num = v => { if (v === '' || v == null) return null; const n = parseFloat(String(v).replace(',', '.')); return Number.isFinite(n) ? n : null; };
const fmtN = n => n == null ? '' : Number(n).toLocaleString('pl-PL', {maximumFractionDigits: 2});
const fmtClock = s => { s = Math.max(0, Math.round(s)); const h = Math.floor(s/3600), m = Math.floor(s%3600/60), x = s%60; return (h ? h + ':' + String(m).padStart(2,'0') : m) + ':' + String(x).padStart(2,'0'); };
const fmtRest = s => s < 60 ? s + ' s' : (s % 60 ? Math.floor(s/60) + ' min ' + (s%60) + ' s' : (s/60) + ' min');
const fmtDur = s => { const m = Math.round(s/60); return m < 60 ? m + ' min' : Math.floor(m/60) + ' h ' + (m%60) + ' min'; };
const fmtDate = (iso, opt={day:'numeric', month:'short'}) => new Date(iso).toLocaleDateString('pl-PL', opt);
const pl = (n, a, b, c) => { const d = n % 10, h = n % 100; return n === 1 ? a : (d >= 2 && d <= 4 && (h < 12 || h > 14)) ? b : c; };
const norm = s => String(s || '').toLowerCase().replace(/ł/g, 'l').normalize('NFD').replace(/[̀-ͯ]/g, '');
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
function relDay(iso){
  const d = new Date(iso); const a = new Date(); a.setHours(0,0,0,0); const b = new Date(d); b.setHours(0,0,0,0);
  const diff = Math.round((a - b) / 864e5);
  if (diff <= 0) return 'dziś'; if (diff === 1) return 'wczoraj'; if (diff < 7) return diff + ' dni temu';
  return fmtDate(iso);
}
/* LS.set zwraca true (zapisano) albo false (nie zapisano: pamięć przeglądarki pełna albo zablokowana). Przy pełnej pamięci najpierw sprzątamy to, co wolno
   (lsGc: konta nieotwierane od 90 dni) i próbujemy raz jeszcze; jeśli nadal się nie da, jeden komunikat na uruchomienie strony – aplikacja działa dalej,
   dane w bazie są bezpieczne, tylko ta przeglądarka ich nie zapamięta (E6-05). */
let lsWarned = false, lsBusy = false;
function lsFull(){
  if (lsWarned) return; lsWarned = true;
  try { toast('Pamięć tej przeglądarki jest pełna – nowe zmiany mogą nie zostać zapamiętane na tym urządzeniu. Zrób kopię zapasową w Ustawieniach i zwolnij miejsce.', 9000); } catch {}
}
const LS = {
  get(k, d){ try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch { return d; } },
  set(k, v){
    let s; try { s = JSON.stringify(v); } catch { return false; }
    try { localStorage.setItem(k, s); return true; }
    catch {
      if (!lsBusy){ lsBusy = true; try { if (lsGc(true)){ try { localStorage.setItem(k, s); return true; } catch {} } } catch {} finally { lsBusy = false; } }
      lsFull(); return false;
    }
  },
  del(k){ try { localStorage.removeItem(k); } catch {} },
};
let toastT, undoFn = null, toastErrOn = false, toastQ = null;
// D8 (E5-11): czas zwykłego komunikatu zależy od długości tekstu (ok. 18 znaków na sekundę + zapas, od 2,6 do 8 s);
// komunikat o błędzie (toastErr) zostaje, aż ktoś go stuknie, a bez stuknięcia znika po 30 s. Zwykły komunikat nie zasłania widocznego błędu:
// czeka (zostaje ostatni) i pokazuje się po zamknięciu błędu.
const TOAST_ERR_MS = 30000;
const toastMs = msg => Math.min(8000, Math.max(2600, 1600 + 55 * String(msg).length));
function toastNow(msg, ms){ const t = $('#toast'); toastErrOn = false; undoFn = null; t.classList.remove('act', 'err'); delete t.dataset.act; t.setAttribute('role', 'status'); t.textContent = msg; t.classList.add('show'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), ms ?? toastMs(msg)); }
function toast(msg, ms){ if (toastErrOn){ toastQ = () => toastNow(msg, ms); return; } toastNow(msg, ms); }
function toastErrEnd(){ const t = $('#toast'); clearTimeout(toastT); toastErrOn = false; t.classList.remove('show', 'err'); delete t.dataset.act; t.setAttribute('role', 'status'); const q = toastQ; toastQ = null; if (q) q(); }
function toastErr(msg){
  toastErrOn = false; toastQ = null;
  toast(msg, TOAST_ERR_MS);   // przez toast(), żeby testy podsłuchujące toast widziały też błędy
  const t = $('#toast'); t.classList.add('err'); t.dataset.act = 'toastClose'; t.setAttribute('role', 'alert'); toastErrOn = true; clearTimeout(toastT); toastT = setTimeout(toastErrEnd, TOAST_ERR_MS);
}
// D8 (E5-11): komunikat błędu zamyka się już przy puszczeniu palca; w WebKit stuknięcie w element bez przycisku nie zawsze składa się na zdarzenie click
document.addEventListener('pointerup', e => { if (toastErrOn && e.target.closest && e.target.closest('#toast.err')) toastErrEnd(); });
// toast z przyciskiem „Cofnij” (kopiowanie w diecie): dłużej widoczny i klikalny
function toastUndo(msg, fn){
  if (toastErrOn){ toastQ = () => toastUndo(msg, fn); return; }
  const t = $('#toast'); undoFn = fn; t.innerHTML = `<span>${esc(msg)}</span><button class="toast-btn" data-act="toastUndo">Cofnij</button>`;
  t.classList.remove('err'); delete t.dataset.act; t.setAttribute('role', 'status'); t.classList.add('show', 'act'); clearTimeout(toastT); toastT = setTimeout(() => { t.classList.remove('show', 'act'); undoFn = null; }, 7000);
}

/* ====================== stan ====================== */
function blankState(){ return {v:2, plans:[], custom:[], settings:{...DEF_SETTINGS}}; }
function flattenPlans(plans){
  const out = [];
  for (const p of Array.isArray(plans) ? plans : []){
    if (!p || typeof p !== 'object') continue;
    if (Array.isArray(p.items)){ out.push({...p, id:p.id || uid(), name:p.name || '', items:p.items}); continue; }
    const days = Array.isArray(p.days) ? p.days : [];
    if (days.length <= 1) out.push({id:p.id || uid(), name:p.name || (days[0] && days[0].name) || '', items:(days[0] && days[0].items) || []});
    else for (const d of days) out.push({id:d.id || uid(), name:[p.name, d.name].filter(Boolean).join(' – '), items:d.items || []});
  }
  return out;
}
// górne granice wpisywanych wartości (bez nich np. 1000000000000 kg zawieszało kalkulator talerzy)
const MAX_SETS = 20;
const LIM = {kg:200, reps:100, sec:3600, tKg:200, tReps:100, tSec:3600, bReps:100};   // bReps (B4): clampSets pilnuje go też w normalize i shareSanitize
const clampV = (f, v) => v == null || !LIM[f] || !Number.isFinite(+v) ? v : Math.min(LIM[f], Math.max(0, +v));
const clampSets = sets => Array.isArray(sets) ? sets.map(t => { if (!t || typeof t !== 'object') return t; const o = {...t}; for (const k in LIM) if (k in o) o[k] = clampV(k, o[k]); if ('warm' in o && o.warm !== true) delete o.warm; return o; }) : sets;
// F2: seria rozgrzewkowa = znacznik `warm: true` przy serii (w planie, w treningu w toku i w zapisanym treningu); brak pola = seria robocza.
// Rozgrzewki nie liczą się do serii tygodnia, objętości, rekordów, Postępów ani podpowiedzi progresji (statystyki biorą `workSets`).
const isWarm = t => !!t && t.warm === true;
const workSets = sets => Array.isArray(sets) ? sets.filter(t => !isWarm(t)) : [];
const workCount = sets => workSets(sets).length;
const warmFlag = t => isWarm(t) ? {warm:true} : {};   // do wpisania w nowym obiekcie serii (nie dodaje pola, gdy serii nie oznaczono)
function normalize(s){
  if (!s || typeof s !== 'object') return blankState();
  const plans = flattenPlans(s.plans).map(p => ({...p, items:(p.items || []).map(it => ({...it, sets:clampSets(it.sets)}))}));
  return {v:2, plans, custom:Array.isArray(s.custom) ? s.custom : [], settings:{...DEF_SETTINGS, ...(s.settings || {})}};
}
/* ---------- czyszczenie kopii danych przy przywracaniu (wzór: shareSanitize) ----------
   Kopia z pliku to dane z zewnątrz: identyfikatory tylko A-Z a-z 0-9 _ -, liczby w granicach LIM i MAX_SETS,
   brakujące serie uzupełnione, trening bez poprawnej daty pomijany. Zwraca też liczbę pominiętych pozycji. */
const SAFE_ID = /^[A-Za-z0-9_-]{1,64}$/;
function importSanitize(rawState, rawSessions){
  let skipped = 0;
  const str = (v, n) => (typeof v === 'string' || typeof v === 'number') ? String(v).slice(0, n) : '';
  const num = (v, a, b, def) => v !== null && v !== '' && v !== undefined && typeof v !== 'boolean' && typeof v !== 'object' && Number.isFinite(+v) ? Math.min(b, Math.max(a, +v)) : def;
  const isObj = v => !!v && typeof v === 'object' && !Array.isArray(v);
  const idOr = (v, used) => { let id = typeof v === 'string' && SAFE_ID.test(v) ? v : uid(); while (used.has(id)) id = uid(); used.add(id); return id; };
  // pola spoza listy: zostają tylko proste wartości (tekst, liczba, tak/nie), bez obiektów
  const extras = (o, known) => { const r = {}; for (const k of Object.keys(o)){ if (known.includes(k) || !/^[A-Za-z][A-Za-z0-9_]{0,29}$/.test(k)) continue; const v = o[k]; if (v === null || typeof v === 'boolean' || (typeof v === 'number' && Number.isFinite(v))) r[k] = v; else if (typeof v === 'string') r[k] = v.slice(0, 500); } return r; };
  const strs = v => Array.isArray(v) ? v.slice(0, 30).filter(x => typeof x === 'string').map(x => x.slice(0, 300)) : [];
  const cleanSets = (sets, time, mustHave) => {
    const out = (Array.isArray(sets) ? sets : []).slice(0, MAX_SETS).filter(isObj).map(t => {
      const o = extras(t, ['reps', 'sec', 'kg', 'rir', 'done', 'bReps', 'warm', ...Object.keys(LIM)]);
      if (time) o.sec = num(t.sec, 0, LIM.sec, mustHave ? 30 : 0); else o.reps = num(t.reps, 0, LIM.reps, mustHave ? 10 : 0);
      o.kg = num(t.kg, 0, LIM.kg, null);
      for (const k of ['tKg', 'tReps', 'tSec']) if (t[k] != null){ const v = num(t[k], 0, LIM[k], null); if (v != null) o[k] = v; }
      if (t.rir != null){ const r = num(t.rir, 0, 10, null); if (r != null) o.rir = r; }
      if (t.bReps != null){ const v = num(t.bReps, 0, LIM.reps, null); if (v != null) o.bReps = v; }   // B4: cel bazowy powtórzeń
      if (t.warm === true) o.warm = true;   // F2: seria rozgrzewkowa
      return o;
    });
    if (!out.length && mustHave) out.push(time ? {sec:30, kg:null} : {reps:10, kg:null});
    return out;
  };
  // --- stan: plany, własne ćwiczenia, ustawienia
  const src = isObj(rawState) ? rawState : {};
  const custom = [], customIds = new Set();
  for (const c of Array.isArray(src.custom) ? src.custom : []){
    if (!isObj(c) || typeof c.id !== 'string' || !SAFE_ID.test(c.id) || customIds.has(c.id)){ skipped++; continue; }
    customIds.add(c.id);
    custom.push({...extras(c, ['id']), id:c.id, name:str(c.name, 80) || 'Ćwiczenie', group:str(c.group, 40), equipment:str(c.equipment, 40), mode:c.mode === 'time' ? 'time' : 'reps',
      steps:strs(c.steps), tips:strs(c.tips), primary:strs(c.primary), secondary:strs(c.secondary), custom:true, level:str(c.level, 20)});
  }
  const st = isObj(src.settings) ? src.settings : {};
  const settings = {...DEF_SETTINGS, ...extras(st, Object.keys(DEF_SETTINGS)),
    restSet:num(st.restSet, 0, LIM.sec, DEF_SETTINGS.restSet), restEx:num(st.restEx, 0, LIM.sec, DEF_SETTINGS.restEx),
    autoRest:typeof st.autoRest === 'boolean' ? st.autoRest : DEF_SETTINGS.autoRest, sound:typeof st.sound === 'boolean' ? st.sound : DEF_SETTINGS.sound, askRir:typeof st.askRir === 'boolean' ? st.askRir : DEF_SETTINGS.askRir,
    bar:num(st.bar, 1, 50, DEF_SETTINGS.bar), perWeek:Math.round(num(st.perWeek, 1, 6, DEF_SETTINGS.perWeek))};
  const planIds = new Set(), plans = [];
  for (const p of flattenPlans(src.plans)){
    if (!isObj(p)) { skipped++; continue; }
    const itemIds = new Set(), items = [];
    for (const it of Array.isArray(p.items) ? p.items : []){
      if (!isObj(it) || typeof it.exId !== 'string' || !SAFE_ID.test(it.exId)){ skipped++; continue; }
      const time = it.mode === 'time';
      const kgAt = num(it.kgAt, 1, 1e14, null);   // B4: kiedy ciężar wpisano ręcznie w planie
      items.push({...extras(it, ['id', 'exId', 'mode', 'rest', 'restAfter', 'note', 'ssNext', 'kgAt', 'sets']), ...(kgAt != null ? {kgAt} : {}), id:idOr(it.id, itemIds), exId:it.exId, mode:time ? 'time' : 'reps',
        rest:num(it.rest, 0, LIM.sec, settings.restSet), restAfter:num(it.restAfter, 0, LIM.sec, settings.restEx), note:str(it.note, 200), ...(it.ssNext != null ? {ssNext:!!it.ssNext} : {}),
        sets:cleanSets(it.sets, time, true)});
    }
    plans.push({...extras(p, ['id', 'name', 'items', 'share']), id:idOr(p.id, planIds), name:str(p.name, 120), items});
  }
  // --- treningi
  const sessIds = new Set(), sessions = [];
  for (const s of Array.isArray(rawSessions) ? rawSessions : []){
    if (!isObj(s)) { skipped++; continue; }
    const t = typeof s.date === 'number' ? s.date : typeof s.date === 'string' ? Date.parse(s.date) : NaN;
    if (!Number.isFinite(t) || t < 0 || t > Date.now() + 864e5 * 366){ skipped++; continue; }
    const ex = [];
    for (const e of Array.isArray(s.ex) ? s.ex : []){
      if (!isObj(e) || typeof e.exId !== 'string' || !SAFE_ID.test(e.exId)){ skipped++; continue; }
      const time = e.mode === 'time', sets = cleanSets(e.sets, time, false);
      if (!sets.length){ skipped++; continue; }
      ex.push({...extras(e, ['exId', 'name', 'mode', 'note', 'sets']), exId:e.exId, name:str(e.name, 120), mode:time ? 'time' : 'reps', ...(typeof e.note === 'string' && e.note ? {note:e.note.slice(0, 300)} : {}), sets});
    }
    if (!ex.length){ skipped++; continue; }
    const safeOrNull = v => typeof v === 'string' && SAFE_ID.test(v) ? v : null;
    sessions.push({...extras(s, ['id', 'date', 'dur', 'planId', 'planName', 'dayId', 'dayName', 'ex']), id:idOr(s.id, sessIds), date:typeof s.date === 'string' && /^\d{4}-\d{2}-\d{2}T/.test(s.date) ? s.date : new Date(t).toISOString(),
      dur:Math.round(num(s.dur, 0, 864e3, 0)), planId:safeOrNull(s.planId), planName:str(s.planName, 120), dayId:safeOrNull(s.dayId), dayName:str(s.dayName, 120) || 'Trening', ex});
  }
  return {state:{v:2, plans, custom, settings}, sessions, skipped};
}
const FIREBASE_CONFIG = /*__FIREBASE_CONFIG__*/null;
const FIRE = !!FIREBASE_CONFIG;
// Klucz witryny reCAPTCHA Enterprise dla App Check (jawny, nie jest tajemnicą; działa tylko z adresu strony). Zlecenie A7.
const APPCHECK_SITE_KEY = '6Lcr4CAuAAAAAIERbAK_BIMB6WkvJnKHypxY0CS4';
let FOLDER = FIRE ? LS.get('dz.folder', null) : null;
let FOLDERS = [];
const lsKey = k => FIRE ? (FOLDER ? `dz.f.${FOLDER.id}.${k}` : null) : 'dz.' + k;
const sortSess = list => (list || []).map(x => x && Array.isArray(x.ex) ? {...x, ex:x.ex.map(e => ({...e, sets:clampSets(e.sets)}))} : x).sort((a, b) => String(b.date).localeCompare(String(a.date)));
let S = normalize(lsKey('state') ? LS.get(lsKey('state'), null) : null);
let SESS = sortSess(lsKey('sessions') ? LS.get(lsKey('sessions'), []) : []);
let ACTIVE = LS.get('dz.active', null);
if (ACTIVE && Array.isArray(ACTIVE.ex)) ACTIVE.ex.forEach(x => { x.sets = clampSets(x.sets); });
const ui = {tab:'trening', planId:null, openItem:null, exQ:'', exGroup:'', exEquip:'', hist:'treningi', progEx:null, progRange:'all', wtRange:'30', showWorkout:false, wMenu:null};
const sheets = [];
let HD = 0, HBASE = '', hPend = 0, hWatch = 0, hQ = [], hQd = false, hDoQ = false;   // „wstecz” (D8, E5-04), niżej: histSync
const store = {mode:FIRE ? 'fire' : 'local', ready:false, slow:false, db:null, uid:null, ref:null, col:null, dirty:false, writing:false, t:null, foldersReady:false, pinBusy:false, fireError:false};

/* Silnik zapisu planów (A6, zrodla/src/zapis.js, plan: zrodla/plany/A6-zapis-planow-i-treningow.md): kolejka zmian osobna dla konta w localStorage (`zq`). */
const zKey = ZP.zKey;
let Z = ZP.fixZ(FIRE && FOLDER ? LS.get(zKey(FOLDER.id), null) : null), zLast = ZP.snap(S);
const zBusy = ZP.newBusy();   // zajętość zapisu osobno dla każdego konta
let zRetryT = null, zRetryN = 0, zWarned = false, zMirrorAt = 0, zMirrorWarned = false, zRenderT = null, zHoldWarned = false, zSizeWarned = false;
const getEx = id => EXMAP.get(id) || S.custom.find(c => c.id === id) || {id, name:'Usunięte ćwiczenie', group:'', equipment:'', mode:'reps', primary:[], secondary:[], steps:[], tips:[], missing:true};
const hasImg = id => EXMAP.has(id);
const planById = id => S.plans.find(p => p.id === id);
function ssRange(list, i){ let a = i, b = i; while (a > 0 && list[a - 1].ssNext) a--; while (b < list.length - 1 && list[b].ssNext) b++; return [a, b]; }
function ssPos(list, i){ const [a, b] = ssRange(list, i); return b > a ? {a, b, n:b - a + 1, k:i - a} : null; }
// E3-15: w superserii obowiązuje dłuższa z przerw (po rundzie i po całej superserii); poza superserią – własna przerwa ćwiczenia. Pominięte się nie liczą.
function ssRest(list, i, f = 'rest'){
  const [a, b] = ssRange(list, i), def = f === 'rest' ? S.settings.restSet : S.settings.restEx;
  const g = list.slice(a, b + 1).filter(x => !x.skip);
  return Math.max(0, ...(g.length ? g : [list[i]]).map(x => +(x[f] ?? def) || 0));
}
function ssUnlink(list, i){ if (i > 0 && list[i - 1]) list[i - 1].ssNext = false; if (list[i]) list[i].ssNext = false; }
function itemRef(el){ const p = planById(el.dataset.plan); const it = p && p.items.find(i => i.id === el.dataset.item); return {p, it}; }
const refAttr = (p, it) => `data-plan="${esc(p.id)}"` + (it ? ` data-item="${esc(it.id)}"` : '');
const nextPlanName = () => { const used = new Set(S.plans.map(p => p.name)); for (let k = 0; k < 26; k++){ const n = 'Plan ' + String.fromCharCode(65 + k); if (!used.has(n)) return n; } return 'Plan ' + (S.plans.length + 1); };
// B6: superseria przesuwa się jako całość; ćwiczenie spoza niej przeskakuje całą sąsiednią superserię (nic nie wsuwa się w środek).
// Zwraca true, gdy coś przesunięto. Ostatnie ćwiczenie każdego bloku ma ssNext=false (czyści też wiszące połączenie na końcu listy).
function moveBlock(list, i, dir){
  const [a, b] = ssRange(list, i); let na, nb;
  if (dir < 0){ if (a <= 0) return false; [na, nb] = ssRange(list, a - 1); }
  else { if (b >= list.length - 1) return false; [na, nb] = ssRange(list, b + 1); }
  const lo = Math.min(a, na), hi = Math.max(b, nb);
  const first = dir < 0 ? list.slice(a, b + 1) : list.slice(na, nb + 1), second = dir < 0 ? list.slice(na, nb + 1) : list.slice(a, b + 1);
  first[first.length - 1].ssNext = false; second[second.length - 1].ssNext = false;
  list.splice(lo, hi - lo + 1, ...first, ...second);
  return true;
}
// czy ćwiczenie (a razem z nim cała jego superseria) może iść w górę / w dół
// dopisanie ćwiczenia na koniec planu: ostatnie ćwiczenie nie może mieć „wiszącego” połączenia ze starszych wersji (przycisk superserii jest tylko
// przy ćwiczeniu, które ma następne), inaczej nowe ćwiczenie samo stałoby się superserią
function planAppend(p, item){ const L = p.items[p.items.length - 1]; if (L && L.ssNext) L.ssNext = false; p.items.push(item); }
function canMoveBlock(list, i, dir){ const [a, b] = ssRange(list, i); return dir < 0 ? a > 0 : b < list.length - 1; }
function move(arr, i, dir){ const j = i + dir; if (j < 0 || j >= arr.length) return; [arr[i], arr[j]] = [arr[j], arr[i]]; }
const hasData = s => s.plans.length || s.custom.length;

