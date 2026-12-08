/* ---------- ĆWICZENIA ---------- */
function allEx(){ return [...EX, ...S.custom]; }
// dodatkowe hasła do wyszukiwarki (inne nazwy, po angielsku)
const EX_ALIAS = {Lying_Leg_Curls:'prone leg curl leg curl', 'Lying_T-Bar_Row':'chest supported t-bar row podparcie'};
function filterEx(q, group, equip){
  const nq = norm(q).trim();
  return allEx().filter(e => (!group || e.group === group) && (!equip || e.equipment === equip) &&
    (!nq || norm([e.name, e.en, e.group, e.equipment, EX_ALIAS[e.id] || '', ...(e.primary || [])].join(' ')).includes(nq)));
}
function groupedRows(list, rowFn){
  let h = '';
  for (const g of GROUPS){
    const items = list.filter(e => e.group === g).sort((a, b) => ORDER(a) - ORDER(b));
    if (!items.length) continue;
    h += `<h2 class="sec-h">${esc(g)} <span class="n">${items.length}</span></h2><div class="exlist">${items.map(rowFn).join('')}</div>`;
  }
  return h || `<p class="muted" style="margin-top:16px">Brak ćwiczeń pasujących do wyszukiwania.</p>`;
}
const ORDER = e => { const k = EX.indexOf(EXMAP.get(e.id)); return k < 0 ? 1e6 + S.custom.indexOf(e) : k; };
const exMeta = e => [e.equipment, (e.primary || []).join(', ')].filter(Boolean).join(' · ');
function vExercises(){
  return `<div class="wrap stack">
    <div class="search">${svg('search','i s')}<input class="input" id="exq" type="search" placeholder="Szukaj, np. wiosłowanie, sztanga, łydki" data-bind="exq" value="${esc(ui.exQ)}" aria-label="Szukaj ćwiczenia"></div>
    <div class="chips" role="group" aria-label="Partia mięśniowa">${['', ...GROUPS].map(g => `<button class="chip" data-act="exGroup" data-g="${esc(g)}" aria-pressed="${ui.exGroup === g}">${g || 'Wszystkie'}</button>`).join('')}</div>
    <div class="row"><select class="input" id="exeq" data-bind="exeq" aria-label="Sprzęt" style="flex:1;min-width:0"><option value="">Każdy sprzęt</option>${EQUIPS.map(q => `<option ${ui.exEquip === q ? 'selected' : ''}>${q}</option>`).join('')}</select>
      <button class="btn" data-act="customNew">${svg('plus','i s')}Własne</button></div>
    <div id="exlist"></div></div>`;
}
function fillExList(){
  const el = $('#exlist'); if (!el) return;
  el.innerHTML = groupedRows(filterEx(ui.exQ, ui.exGroup, ui.exEquip), e =>
    `<button class="exrow" data-act="exOpen" data-id="${esc(e.id)}">${thumb(e.id)}<span><span class="nm">${esc(e.name)}</span><span class="meta" style="display:block">${esc(exMeta(e))}</span></span>${svg('chev','i s chev')}</button>`);
}
// Filmy z YouTube po polsku. Najpierw seria „Atlas ćwiczeń – Michał Wrzosek” (Olimp); gdzie jej nie ma,
// inne polskie filmy z techniką (głównie Atlas Ćwiczeń SFD). Bez filmu albo bez internetu zostaje animacja.
const YT_SRC = {W:'Michał Wrzosek, Atlas ćwiczeń (Olimp)', S:'Atlas Ćwiczeń SFD', D:'Atlas ćwiczeń DWS', F:'FitNOW.pl', P:''};
const YTV = {};
const addYT = (src, o) => Object.entries(o).forEach(([k, v]) => { YTV[k] = {v, src}; });
addYT('W', {
  'Barbell_Bench_Press_-_Medium_Grip':'TXdnlwrBaT4', Dumbbell_Bench_Press:'QApcl3o3tE0', Incline_Dumbbell_Press:'PUsjTUrXLUI',
  Cable_Crossover:'fPP2iNBmGpo', Pushups:'pWnb2fIZSn0', 'Dips_-_Chest_Version':'hLtA-VuZMus', 'Dips_-_Triceps_Version':'hLtA-VuZMus',
  Pullups:'zl48yliAeYs', 'Wide-Grip_Lat_Pulldown':'8igLvt5GZNc', 'One-Arm_Dumbbell_Row':'wG_5hb6qsgI', Seated_Cable_Rows:'wCz9JH3kkz8',
  Barbell_Deadlift:'_WP24aEFjFU', Hyperextensions_Back_Extensions:'ufbZwgVDYhg', Standing_Military_Press:'4YQ1WG0uL_g',
  Side_Lateral_Raise:'dxC3S2ixd64', Front_Dumbbell_Raise:'0ZslV4JJkIg', Face_Pull:'7nUMdDOEU5g', Standing_Biceps_Cable_Curl:'pgI_g0ZGrXg',
  'EZ-Bar_Skullcrusher':'NkRUEqXdOPs', Bench_Dips:'RYUwvb8O7a4', Barbell_Squat:'0wChHrrc4rg', Goblet_Squat:'VUL9p7uI3Rk',
  Dumbbell_Lunges:'cCuC96Uj6WU', Dumbbell_Rear_Lunge:'dUR5KqgtAds', Dumbbell_Step_Ups:'2PhpGR8HvlI', Good_Morning:'KvJOcge9ib0',
  Barbell_Hip_Thrust:'yz7IW0gQECI', Plank:'fh7dXuqwkFI', Cable_Crunch:'6KlUGwZxdRE', Hanging_Leg_Raise:'JNm5q3cUhFo',
  Russian_Twist:'AwoiVWAi4bo', Mountain_Climbers:'Ivvn7_CI77Q', 'One-Arm_Kettlebell_Swings':'fC1fb06_VWE', Pallof_Press:'KyJBb3s1EPE',
});
addYT('S', {
  'Barbell_Incline_Bench_Press_-_Medium_Grip':'voKocA7kblo', Dumbbell_Flyes:'pzb2P55g8vc', Butterfly:'vSwGglMtDhs', Machine_Bench_Press:'DgasTNLyQcg',
  'Straight-Arm_Dumbbell_Pullover':'tBGPh0r0w3I', 'Chin-Up':'HkZH3rgnTUo', 'V-Bar_Pulldown':'R5dUPJWmMpw', Bent_Over_Barbell_Row:'PaqvesLOcpA',
  'Reverse_Grip_Bent-Over_Rows':'3xWUgeOXb_Q', 'T-Bar_Row_with_Handle':'-XD4HXqqdNY', Leverage_Iso_Row:'pU4aOW2yBGw', Sumo_Deadlift:'J6sZ8J5Zo2Q',
  Barbell_Shrug:'8SMJ56w_sPM', Dumbbell_Shrug:'7kKQpAdOsXM', Seated_Dumbbell_Press:'XhCtAly3Kj0', Arnold_Dumbbell_Press:'Q1tpgtNxgeQ',
  Machine_Shoulder_Military_Press:'CEOnwf1qjyo', Reverse_Flyes:'0R7zaVMjoyU', Upright_Barbell_Row:'UJN3gVIvNk4', Barbell_Curl:'415ZedAmmGg',
  Dumbbell_Alternate_Bicep_Curl:'1IdQyaVmCMo', Incline_Dumbbell_Curl:'pBb63SovXhQ', Preacher_Curl:'BPxCVAz0gbA', Concentration_Curls:'kt63lmiVck0',
  Triceps_Pushdown:'qM10SRGkZPs', 'Triceps_Pushdown_-_Rope_Attachment':'m0wu8oTCso0', Standing_Dumbbell_Triceps_Extension:'lRJz0tqLlpk',
  'Close-Grip_Barbell_Bench_Press':'cm_68gAawDA', Tricep_Dumbbell_Kickback:'wW_G7mAvELo', Front_Barbell_Squat:'rdCcNWe7j1s',
  Bodyweight_Squat:'artFx1gn52s', Leg_Press:'HIAWxO-NPpA', Hack_Squat:'RJ4u3rJxE8g', Smith_Machine_Squat:'0N62juykh1s',
  Barbell_Walking_Lunge:'NfPDzdEyL74', Leg_Extensions:'zmpFEl7NFG0', Seated_Leg_Curl:'8zBPlAB8nkw', 'One-Legged_Cable_Kickback':'6DQFHs5JoZw',
  Thigh_Abductor:'NMPxVVsOluA', Thigh_Adductor:'uYR3YXexVx8', Seated_Calf_Raise:'oPvL4J_B-zk', Calf_Press_On_The_Leg_Press_Machine:'Ms0zzmzw6TE',
  Crunches:'R3gkCOj3NB0', Ab_Crunch_Machine:'ufOw92cUjqg',
});
addYT('D', {'Standing_Low-Pulley_Deltoid_Raise':'-wICgEt29F8', Hammer_Curls:'cXCiPnzzuQc', Side_Bridge:'BGyKfbpSeu4'});
addYT('F', {'EZ-Bar_Curl':'ik2JQgK-Cys', Reverse_Crunch:'7XpO7eJc42E'});
addYT('P', {
  'Lying_T-Bar_Row':'q6y0vY4e4Nw',
  Decline_Barbell_Bench_Press:'VMcT1xm6FZA', Incline_Dumbbell_Flyes:'BNVEYL__TM0', 'Band_Assisted_Pull-Up':'nlt0cSXqry4',
  'Straight-Arm_Pulldown':'lhcbV0AiO48', Inverted_Row:'Eh1HhDGrOVE', Dumbbell_Incline_Row:'78DW0BFqSjs', Trap_Bar_Deadlift:'gfNltMkp5Jk',
  Reverse_Machine_Flyes:'ePjds8o0syg', Band_Pull_Apart:'aLRUFilFA2g', External_Rotation_with_Cable:'kD50h6f7cvk',
  Cable_Rope_Overhead_Triceps_Extension:'csLDdPwdkic', Split_Squat_with_Dumbbells:'yHA1ybrvKJE', Romanian_Deadlift:'U-4JcJ7GHi0',
  'Stiff-Legged_Dumbbell_Deadlift':'TuAYDZNrdMs', Lying_Leg_Curls:'q4jACUe9UEM', Barbell_Glute_Bridge:'FppWbNtY9Qs',
  Single_Leg_Glute_Bridge:'YYswY02_j9Q', Standing_Calf_Raises:'NBUnlzg3IXc', Knee_Hip_Raise_On_Parallel_Bars:'W56NCQrp6bw',
  Ab_Roller:'yN47bwkUeMA', Dead_Bug:'TzpwuC73gJs', Farmers_Walk:'NcjHxH528-Y', Battling_Ropes:'0BwzXubwLXo',
  Running_Treadmill:'jckRarSPT-U', Bicycling_Stationary:'lLv-dGP14Cw', Rowing_Stationary:'k4rwI18ggLE', Elliptical_Trainer:'Gi-qefDEAmA',
  Rope_Jumping:'4Op28LaWlZ4',
});
const ytWatch = v => `https://www.youtube.com/watch?v=${v}`;
function mediaHTML(id){
  if (YTV[id] && !ytBroken) return ytFigure(id);
  return animFigure(id);
}
function ytFigure(id){
  const {v, src} = YTV[id], who = YT_SRC[src];
  return `<figure class="media yt" data-yt="${esc(v)}" data-ex="${esc(id)}">
    <span class="yt-stage"><span class="yt-ph" style="background-image:url(https://i.ytimg.com/vi/${esc(v)}/hqdefault.jpg)"></span><span class="yt-frame"></span><button class="yt-shield" data-act="ytToggle" aria-label="Odtwórz albo zatrzymaj film" tabindex="-1"><span class="yt-big" aria-hidden="true">${svg('play')}</span></button></span>
    <span class="anim-ctl"><button class="iconbtn sm" data-act="ytToggle" aria-label="Odtwórz">${svg('play', 'i s')}</button>
      <input type="range" min="0" max="1000" step="1" value="0" aria-label="Moment filmu" disabled>
      <span class="yt-time">0,0 s</span></span>
    <span class="yt-row"><span class="yt-lbl">Tempo</span><button class="btn sm" data-act="ytRate" data-r="0.25" aria-pressed="false" disabled>¼×</button><button class="btn sm" data-act="ytRate" data-r="0.5" aria-pressed="false" disabled>½×</button><button class="btn sm" data-act="ytRate" data-r="1" aria-pressed="true" disabled>1×</button>
      <span class="yt-sp"></span><button class="iconbtn sm" data-act="ytSound" aria-pressed="false" aria-label="Włącz dźwięk" disabled>${svg('mute','i s')}</button><a class="iconbtn sm" href="${ytWatch(v)}" target="_blank" rel="noopener" aria-label="Otwórz film na YouTube">${svg('yt','i s')}</a></span>
    <figcaption class="anim-note">${who ? `Film: ${esc(who)}, YouTube.` : 'Film z YouTube.'} Włączy się po stuknięciu w miniaturę. Suwakiem przewiniesz ruch, tempem go zwolnisz.</figcaption></figure>`;
}
function animFigure(id){
  if (typeof ANIM !== 'undefined' && ANIM.has(id)){
    const playing = !reduced;
    return `<figure class="media anim" data-anim="${esc(id)}">
      <span class="anim-stage" role="img" aria-label="Animacja ruchu: ${esc(getEx(id).name)}">${ANIM.svg(id, 0)}</span>
      <span class="anim-ctl"><button class="iconbtn sm" data-act="animPlay" aria-label="${playing ? 'Zatrzymaj' : 'Odtwórz'}">${svg(playing ? 'pause' : 'play', 'i s')}</button>
        <input type="range" min="0" max="1000" step="1" value="0" aria-label="Moment ruchu">
        <button class="btn sm" data-act="animSlow" aria-pressed="false">Wolniej</button></span>
      <span class="anim-ph"><span>Faza: <b class="anim-lbl"></b></span><span class="anim-pct"></span></span>
      <figcaption class="anim-note"><i></i>na czerwono mięśnie, które pracują najmocniej. Szare sylwetki w tle pokazują początek i koniec ruchu, przerywana linia tor ciężaru. Suwakiem zatrzymasz ruch w dowolnym miejscu.</figcaption></figure>`;
  }
  if (!hasImg(id)) return `<figure class="media"><div class="ph-big" aria-hidden="true">${esc((getEx(id).name || '?').charAt(0))}</div></figure>`;
  const src = `img/${encodeURIComponent(id)}.jpg`;
  return `<figure class="media"><span class="frames"><img class="a" src="${src}" alt="${esc(getEx(id).name)}: pozycja startowa i końcowa"><img class="b" src="${src}" alt=""></span>
    <span class="ctl"><button data-act="mediaToggle">${reduced ? 'Pokaż koniec ruchu' : 'Zatrzymaj'}</button></span></figure>`;
}

// Odtwarzacz animacji w karcie ćwiczenia: jedna pętla, działa tylko gdy karta jest otwarta.
const AP = {id:null, el:null, u:0, playing:false, slow:false, raf:0, last:0, drawn:0};
function animMount(){
  const fig = $('#sheet [data-anim]');
  if (!fig){ animStop(); return; }
  AP.id = fig.dataset.anim; AP.el = fig; AP.u = 0; AP.playing = !reduced; AP.slow = false; AP.last = performance.now();
  const r = fig.querySelector('input[type=range]');
  r.addEventListener('input', () => { AP.u = r.value / 1000; animSetPlaying(false); animDraw(); });
  animDraw();
  if (!AP.raf) AP.raf = requestAnimationFrame(animTick);
}
function animStop(){ if (AP.raf) cancelAnimationFrame(AP.raf); AP.raf = 0; AP.id = null; AP.el = null; }
function animSetPlaying(on){
  AP.playing = on; AP.last = performance.now();
  const b = AP.el && AP.el.querySelector('[data-act="animPlay"]');
  if (b){ b.innerHTML = svg(on ? 'pause' : 'play', 'i s'); b.setAttribute('aria-label', on ? 'Zatrzymaj' : 'Odtwórz'); }
}
function animDraw(){
  if (!AP.el || !AP.el.isConnected){ animStop(); return; }
  AP.el.querySelector('.anim-stage').innerHTML = ANIM.svg(AP.id, AP.u);
  const inf = ANIM.info(AP.id, AP.u);
  AP.el.querySelector('.anim-lbl').textContent = inf.label;
  AP.el.querySelector('.anim-pct').textContent = inf.cyc ? '' : inf.pct + '% zakresu ruchu';
  const r = AP.el.querySelector('input[type=range]'); if (document.activeElement !== r) r.value = Math.round((((AP.u % 1) + 1) % 1) * 1000);
}
function animTick(now){
  AP.raf = 0;
  if (!AP.el || !AP.el.isConnected){ animStop(); return; }
  if (AP.playing && !document.hidden){
    const dt = Math.min(0.1, (now - AP.last) / 1000); AP.last = now;
    AP.u = (AP.u + dt / (ANIM.dur(AP.id) * (AP.slow ? 2.2 : 1))) % 1;
    if (now - AP.drawn > 30){ AP.drawn = now; animDraw(); }
  } else AP.last = now;
  AP.raf = requestAnimationFrame(animTick);
}

// Odtwarzacz filmu YouTube w karcie ćwiczenia: bez dźwięku, w pętli, z suwakiem i tempem.
// E6-02: samo otwarcie karty pokazuje tylko miniaturę; odtwarzacz YouTube ładuje się dopiero po stuknięciu w nią (albo w „Odtwórz”).
// Bez internetu (albo gdy YouTube się nie wczyta) karta wraca do animacji.
let ytBroken = false, ytApi = null;
const YP = {el:null, p:null, ready:false, loading:false, dur:0, drag:false, raf:0};
function ytLoadApi(){
  if (window.YT && YT.Player) return Promise.resolve();
  if (ytApi) return ytApi;
  ytApi = new Promise((res, rej) => {
    const prev = window.onYouTubeIframeAPIReady;
    window.onYouTubeIframeAPIReady = () => { if (prev) prev(); res(); };
    const s = document.createElement('script'); s.src = 'https://www.youtube.com/iframe_api'; s.async = true;
    s.onerror = () => rej(new Error('yt'));
    document.head.appendChild(s);
    setTimeout(() => rej(new Error('yt-timeout')), 12000);
  }).catch(e => { ytApi = null; throw e; });
  return ytApi;
}
const ytFmt = t => Math.max(0, t).toFixed(1).replace('.', ',') + ' s';
function ytMount(){
  const fig = $('#sheet [data-yt]');
  if (!fig){ ytStop(); return; }
  if (YP.el === fig) return;
  ytStop();
  YP.el = fig;
  const r = fig.querySelector('input[type=range]');
  const seek = final => { if (!YP.ready || !(YP.dur > 0)) return; const t = YP.dur * r.value / 1000; YP.p.seekTo(t, final); fig.querySelector('.yt-time').textContent = ytFmt(t); };
  r.addEventListener('pointerdown', () => { YP.drag = true; if (YP.ready) YP.p.pauseVideo(); });
  r.addEventListener('input', () => { YP.drag = true; if (YP.ready) YP.p.pauseVideo(); seek(false); });
  r.addEventListener('change', () => { seek(true); YP.drag = false; });
  if (!navigator.onLine) ytFallback(fig);
}
function ytStart(){
  const fig = YP.el;
  if (!fig || !fig.isConnected || YP.loading || YP.ready) return;
  if (!navigator.onLine){ ytFallback(fig); return; }
  YP.loading = true; fig.classList.add('loading');
  fig.querySelector('.anim-ctl [data-act="ytToggle"]').disabled = true;
  ytLoadApi().then(() => {
    if (YP.el !== fig || !fig.isConnected) return;
    YP.p = new YT.Player(fig.querySelector('.yt-frame'), {
      host: 'https://www.youtube-nocookie.com', videoId: fig.dataset.yt,
      playerVars: {autoplay: 0, mute: 1, controls: 0, playsinline: 1, rel: 0, iv_load_policy: 3, disablekb: 1, fs: 0, origin: location.origin},
      events: {
        onReady: () => {
          if (YP.el !== fig) return;
          YP.ready = true; YP.dur = YP.p.getDuration() || 0; YP.p.mute();
          fig.querySelectorAll('[disabled]').forEach(x => x.disabled = false);
          fig.classList.remove('loading');
          YP.p.playVideo();   // użytkownik stuknął, więc film startuje także przy ograniczonym ruchu
          if (!YP.raf) YP.raf = requestAnimationFrame(ytTick);
        },
        onStateChange: ev => {
          if (YP.el !== fig) return;
          if (ev.data === 1){ fig.classList.add('on'); fig.classList.remove('loading'); if (!YP.dur) YP.dur = YP.p.getDuration() || 0; }
          if (ev.data === 0){ YP.p.seekTo(0, true); YP.p.playVideo(); }
          const on = ev.data === 1 || ev.data === 3, b = fig.querySelector('.anim-ctl [data-act="ytToggle"]');
          b.innerHTML = svg(on ? 'pause' : 'play', 'i s'); b.setAttribute('aria-label', on ? 'Zatrzymaj' : 'Odtwórz');
        },
        onError: () => { if (YP.el === fig) ytFallback(fig); },
      },
    });
  }).catch(() => { ytBroken = true; if (YP.el === fig) ytFallback(fig); });
}
function ytFallback(fig){
  const id = fig.dataset.ex;
  ytStop();
  if (!fig.isConnected) return;
  fig.outerHTML = animFigure(id);
  animMount();
}
function ytStop(){
  if (YP.raf) cancelAnimationFrame(YP.raf);
  if (YP.p) try { YP.p.destroy(); } catch (e) {}
  YP.el = null; YP.p = null; YP.ready = false; YP.loading = false; YP.dur = 0; YP.drag = false; YP.raf = 0;
}
function ytTick(){
  YP.raf = 0;
  if (!YP.el || !YP.el.isConnected){ ytStop(); return; }
  if (YP.ready && !YP.drag && YP.dur > 0){
    const t = YP.p.getCurrentTime() || 0, r = YP.el.querySelector('input[type=range]');
    if (document.activeElement !== r) r.value = Math.round(Math.min(1, t / YP.dur) * 1000);
    YP.el.querySelector('.yt-time').textContent = ytFmt(t);
  }
  YP.raf = requestAnimationFrame(ytTick);
}
function ytToggle(){ if (!YP.ready){ ytStart(); return; } const st = YP.p.getPlayerState(); (st === 1 || st === 3) ? YP.p.pauseVideo() : YP.p.playVideo(); }

/* ---------- mapa mięśni (sylwetka z przodu i z tyłu) ---------- */
// nasze nazwy mięśni → obszary manekina (sufiks F/B = tylko przód / tylko tył)
const MUSCLE_REGIONS = {
  'klatka piersiowa':['chest'], 'barki':['delts'], 'biceps':['biceps'], 'triceps':['triceps'], 'przedramiona':['forearm'],
  'brzuch':['abs','obliques'], 'czworogłowe uda':['quads'], 'przywodziciele':['adductors'], 'odwodziciele':['abductors'],
  'pośladki':['glutes','abductors'], 'dwugłowe uda':['hamstrings'], 'łydki':['calves'], 'najszerszy grzbietu':['lats'],
  'środek pleców':['midback','trapsB'], 'prostowniki grzbietu':['erectors'], 'kaptury':['traps'], 'szyja':['neck'],
};
const GROUP_MUSCLES = {'Klatka piersiowa':['klatka piersiowa'], 'Plecy':['najszerszy grzbietu','środek pleców'], 'Barki':['barki'],
  'Biceps':['biceps'], 'Triceps':['triceps'], 'Czworogłowe uda':['czworogłowe uda'], 'Dwugłowe uda':['dwugłowe uda'],
  'Pośladki i biodra':['pośladki'], 'Łydki':['łydki'], 'Brzuch':['brzuch']};
// E7-04: mięśnie do wyboru w formularzu własnego ćwiczenia – te same ogólne nazwy, które manekin przelicza na szczegółowe (MUSCLE_COARSE).
// Wybór zapisuje się w polach primary / secondary (jak w ćwiczeniach z bazy); puste primary = mięśnie z partii (GROUP_MUSCLES), jak dotąd.
const CF_MUSCLES = ['klatka piersiowa', 'najszerszy grzbietu', 'środek pleców', 'kaptury', 'prostowniki grzbietu', 'barki', 'biceps', 'triceps', 'przedramiona',
  'brzuch', 'czworogłowe uda', 'dwugłowe uda', 'pośladki', 'przywodziciele', 'odwodziciele', 'łydki', 'szyja'];
const cfPicked = list => CF_MUSCLES.filter(m => (list || []).includes(m));
const cfMusSum = f => f.primary.length || f.secondary.length ? [f.primary.length ? 'główne: ' + cfPicked(f.primary).join(', ') : 'główne: z partii', f.secondary.length ? 'pomocnicze: ' + cfPicked(f.secondary).join(', ') : ''].filter(Boolean).join(' · ') : 'z partii, bez pomocniczych';
function cfMuscles(f){
  const group = (r, label) => `<div class="field"><span class="lbl">${label}</span><div class="chips" role="group" aria-label="${label}">${CF_MUSCLES.map(m => `<button class="chip" data-act="cfMus" data-r="${r}" data-m="${m}" aria-pressed="${f[r].includes(m)}">${m}</button>`).join('')}</div></div>`;
  return `<details class="cf-mus" ${f.primary.length || f.secondary.length ? 'open' : ''}><summary><span class="lbl">Mięśnie (opcjonalnie)</span><span class="cf-sum">${esc(cfMusSum(f))}</span></summary>
    <div class="stack">${group('primary', 'Główne')}${group('secondary', 'Pomocnicze')}
    <p class="note" style="margin:0">Mięsień główny to 1 seria na mapie tygodnia i w ocenie planu, pomocniczy pół. Bez wyboru głównych liczę mięśnie z partii.</p></div></details>`;
}
function musclesOf(e){
  const primary = (e.primary || []).length ? e.primary : (GROUP_MUSCLES[e.group] || []);
  return {primary, secondary:e.secondary || []};
}
// Szczegółowe mięśnie ćwiczenia: z tabeli MUSCLE_EX, a dla ćwiczeń własnych przeliczone z ogólnych nazw.
function exMuscles(e){
  if (typeof MUSCLE_EX !== 'undefined' && MUSCLE_EX[e.id]) return MUSCLE_EX[e.id];
  const {primary, secondary} = musclesOf(e);
  const conv = list => [...new Set(list.flatMap(m => typeof MUSCLE_COARSE !== 'undefined' && Object.prototype.hasOwnProperty.call(MUSCLE_COARSE, m) ? MUSCLE_COARSE[m] : []))];
  let p = conv(primary);
  if (!p.length) p = conv(GROUP_MUSCLES[e.group] || []);   // zapisane primary nic nie mówi manekinowi (np. obce nazwy z kopii): mięśnie z partii
  return {p, s:conv(secondary).filter(k => !p.includes(k))};   // mięsień główny nie powtarza się wśród pomocniczych (obły większy jest w dwóch ogólnych nazwach)
}
// Manekin 3D (obracany) jest dostępny w wersji webowej: window.M3D = {js, glb}. W innym razie płaski manekin.
const has3D = (() => { try { return !!(window.M3D && document.createElement('canvas').getContext('webgl')); } catch (e) { return false; } })();
let bmPref = (() => { try { return localStorage.getItem('bmMode') || '3d'; } catch (e) { return '3d'; } })();
// Manekin pokazuje stabilizatory (st) tym samym jasnym kolorem co pomocnicze; różnicę opisują legenda i lista pod nim.
const bmShown = m => ({p:m.p, s:[...m.s, ...(m.st || [])]});
function bodyMap(e){
  if (typeof BODYMAP === 'undefined') return '';
  const m = exMuscles(e), st = m.st || [], light = bmShown(m).s;
  if (!m.p.length && !light.length) return '';
  const label = [m.p.length ? 'główne: ' + m.p.map(muscleName).join(', ') : '', m.s.length ? 'pomocnicze: ' + m.s.map(muscleName).join(', ') : '', st.length ? 'stabilizujące: ' + st.map(muscleName).join(', ') : ''].filter(Boolean).join('; ');
  const lightTxt = [m.s.length ? 'pomocnicze' : '', st.length ? 'stabilizujące' : ''].filter(Boolean).join(' i ');
  const legend = `<figcaption class="legend"><span><i style="background:var(--hl)"></i>główne</span>${light.length ? `<span><i style="background:var(--hl2)"></i>${lightTxt}</span>` : ''}</figcaption>`;
  if (!has3D) return `<figure class="bodymap" style="margin:0" role="img" aria-label="Pracujące mięśnie, ${esc(label)}">${bodyMapFigs(bmShown(m))}${legend}</figure>`;
  const d3 = bmPref !== '2d';
  return `<figure class="bodymap bm-has3d" style="margin:0" aria-label="Pracujące mięśnie, ${esc(label)}" data-ex="${esc(e.id)}">
    <span class="bm-seg" role="group" aria-label="Widok manekina"><button data-act="bmMode" data-m="3d" aria-pressed="${d3}">3D</button><button data-act="bmMode" data-m="2d" aria-pressed="${!d3}">Płaski</button></span>
    <span class="bm3d idle"${d3 ? '' : ' hidden'}><span class="bm3d-host"></span><button class="bm3d-load" data-act="bm3dLoad">${bodyMapFigs(bmShown(m)).replace(/(id="|url\(#)bm/g, '$1bmi')}<span class="bm3d-cta">Stuknij, żeby wczytać model 3D</span></button><span class="bm3d-msg">Wczytuję model 3D…</span>
      <span class="bm3d-bar"><button class="btn sm" data-act="bmView" data-v="front">Przód</button><button class="btn sm" data-act="bmView" data-v="right">Bok</button><button class="btn sm" data-act="bmView" data-v="back">Tył</button></span>
      <span class="bm3d-hint">Przesuń palcem w bok, żeby obrócić · dwa palce przybliżają</span>
      <span class="bm3d-credit">BodyParts3D (CC BY-SA)</span></span>
    <span class="bm-flat"${d3 ? ' hidden' : ''}>${bodyMapFigs(bmShown(m))}</span>
    ${legend}</figure>`;
}
// jeden obracany manekin naraz (w otwartej karcie)
const BM3 = {v:null, host:null, mod:null, io:null};
function bm3dStop(){ if (BM3.io) BM3.io.disconnect(); BM3.io = null; if (BM3.v) try { BM3.v.dispose(); } catch (e) {} BM3.v = null; BM3.host = null; }
// E6-02: w karcie ćwiczenia model (i three.js) ładuje się po stuknięciu w manekina albo gdy widać co najmniej BM3_SEEN jego miejsca.
// Mapa tygodnia (data-week) działa jak dotąd.
const BM3_SEEN = .6;
function bm3dGo(fig){
  if (!fig.isConnected) return;
  fig.dataset.go = '1'; fig.querySelector('.bm3d').classList.remove('idle'); fig.querySelector('.bm3d-load')?.remove();
  bm3dMount();
}
function bm3dWatch(fig){
  if (!window.IntersectionObserver) return;
  BM3.io = new IntersectionObserver(list => { if (list.some(x => x.isIntersecting && x.intersectionRatio >= BM3_SEEN - .01)) bm3dGo(fig); }, {threshold:BM3_SEEN});
  BM3.io.observe(fig.querySelector('.bm3d-host'));
}
function bm3dMount(){
  const fig = topSheet() ? $('#sheet .bm-has3d') : $('#view .bm-has3d'), host = fig && fig.querySelector('.bm3d-host');
  if (!host || fig.querySelector('.bm3d').hidden){ bm3dStop(); return; }
  if (!fig.dataset.week && !fig.dataset.go){ bm3dStop(); bm3dWatch(fig); return; }
  if (BM3.host === host) return;
  bm3dStop(); BM3.host = host;
  const msg = fig.querySelector('.bm3d-msg'), week = !!fig.dataset.week, e = week ? null : getEx(fig.dataset.ex);
  (BM3.mod ? Promise.resolve(BM3.mod) : import(window.M3D.js)).then(mod => {
    BM3.mod = mod;
    if (BM3.host !== host || !host.isConnected) return;
    BM3.v = mod.mount(host, {url:window.M3D.glb, groups:MUSCLE_GROUPS, spin:false, touch:'pan-y', dist:4.1,
      onReady:() => { msg.hidden = true; }, onError:() => { bm3dFallback(fig); }});
    if (week) BM3.v.setHeat(wkHeat(weekStats())); else BM3.v.set(bmShown(exMuscles(e)));
  }).catch(() => bm3dFallback(fig));
}
function bm3dFallback(fig){
  bm3dStop();
  if (!fig.isConnected) return;
  fig.querySelector('.bm3d').hidden = true; fig.querySelector('.bm-flat').hidden = false;
  fig.querySelectorAll('[data-act="bmMode"]').forEach(b => b.setAttribute('aria-pressed', b.dataset.m === '2d'));
}
