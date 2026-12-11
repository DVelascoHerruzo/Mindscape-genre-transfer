/* Mindscape site: routing, the Studio (clip × target × strength × method → takes) and the "where models run" dialog.
   Vocabulary and rules: docs/CONSTITUTION.md. Data: js/config.js, demo/manifest.json, demo/metrics.json. */
(function () {
  'use strict';

  const CFG = window.MS_CONFIG;
  const QS = (document.currentScript && new URL(document.currentScript.src).search) || ''; // ?v=<deploy>
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const DESKTOP_MQ = window.matchMedia('(min-width: 1100px)'); // must match css/style.css
  const VIEWS = ['studio', 'compare', 'models', 'results', 'about'];
  const SLOT = { vae: 1, 'ace-step-lora': 2, musicgen: 3, midi: 0 };
  const player = window.MSPlayer;

  const genre = (id) => CFG.genres.find((g) => g.id === id);
  const method = (id) => CFG.methods.find((m) => m.id === id);
  const preset = (id) => CFG.presets.find((p) => p.id === id);
  const isServerMethod = (id) => method(id).runs.includes('server') && !method(id).runs.includes('browser');
  const ROUTE_STORE = 'mindscape.route';

  const state = {
    view: 'studio',
    clip: null,          // { id, kind, name, file, url, buffer, duration, demo, genre, analysis, analysing, midiJob }
    target: 'jazz',
    preset: 'balanced',
    method: 'vae',
    ab: 'original',
    takes: [],           // { key, clipId, method, target, preset, variant, url, blob, kind: live|gallery, seconds, ext }
    current: null,       // the take heard as "Styled"
    busy: false,
    owner: 'studio',
    manifest: null,
    metrics: null,
    vaeMeta: null,
    moved: null,         // { point, moved, target } from the last VAE render
    route: 'hf',         // where ACE-Step and MusicGen run: hf (public Hugging Face Spaces) | server (our GPU server)
  };
  try { state.route = localStorage.getItem(ROUTE_STORE) || (window.MSServer.url ? 'server' : 'hf'); } catch (e) { /* private mode */ }
  if (window.MSServer.linked) { // a ?server= link means "use this server"
    state.route = 'server';
    try { localStorage.setItem(ROUTE_STORE, 'server'); } catch (e) { /* private mode */ }
  }
  if (!['hf', 'server'].includes(state.route)) state.route = 'hf';
  let clipCounter = 0;

  /* ---------------- helpers ---------------- */
  function toast(msg, ms) {
    const t = $('#toast');
    t.textContent = msg;
    t.classList.add('is-on');
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => t.classList.remove('is-on'), ms || 4200);
  }
  const mmss = (s) => { s = Math.max(0, Math.floor(s || 0)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
  const slug = (s) => (s || 'clip').toLowerCase().replace(/\.[a-z0-9]+$/, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 40) || 'clip';
  const repoUrl = (path) => CFG.repo + (path ? '/blob/prod/' + path : '');

  async function decodeBlob(blob) {
    const ab = await blob.arrayBuffer();
    const ctx = new OfflineAudioContext(2, 1, 44100);
    try { return await ctx.decodeAudioData(ab); }
    catch (e) { throw new Error('Could not decode this file. Try an MP3 or WAV.'); }
  }

  function bufferSlice(buffer, seconds) {
    const len = Math.min(buffer.length, Math.round(seconds * buffer.sampleRate));
    const out = new AudioBuffer({ numberOfChannels: buffer.numberOfChannels, length: len, sampleRate: buffer.sampleRate });
    for (let c = 0; c < buffer.numberOfChannels; c++) out.copyToChannel(buffer.getChannelData(c).subarray(0, len), c);
    return out;
  }

  function monoBuffer(wav, rate) {
    const b = new AudioBuffer({ numberOfChannels: 1, length: wav.length, sampleRate: rate });
    b.copyToChannel(wav, 0);
    return b;
  }

  /* ---------------- routing ---------------- */
  function route() {
    const h = location.hash.replace(/^#/, '').split(/[&?]/)[0];
    const view = VIEWS.includes(h) ? h : 'studio';
    state.view = view;
    document.body.dataset.view = view;
    $$('.view').forEach((v) => { v.hidden = v.dataset.view !== view; });
    $$('[data-nav]').forEach((a) => { if (a.dataset.nav === view) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
    window.MSCharts.hideTip();
    if (view !== 'studio' && view !== 'compare') { /* reading pages keep playing */ }
    if (h && VIEWS.includes(h)) window.scrollTo({ top: 0, behavior: 'instant' in window ? 'instant' : 'auto' });
  }

  /* ---------------- palette ---------------- */
  function applyTheme() {
    const heard = state.ab === 'styled' && state.current ? genre(state.current.target) : null;
    const g = heard || CFG.original;
    window.MSBackground.setPalette(g.palette);
    document.documentElement.style.setProperty('--accent', g.accent);
    document.body.dataset.theme = heard ? heard.id : 'original';
  }

  /* ---------------- wheel ---------------- */
  let wheel = null;
  function buildWheel() {
    wheel = window.MSWheel($('#wheel'), {
      genres: CFG.genres.map((g) => ({ id: g.id, label: g.label })),
      presets: CFG.presets.map((p) => ({ id: p.id, label: p.label })),
      onGenre: (id) => { state.target = id; syncSelection(); },
      onPreset: (id) => { state.preset = id; syncSelection(); },
      onCenter: () => setAB(state.ab === 'styled' ? 'original' : 'styled'),
    });
    wheel.setGenre(state.target, true);
    wheel.setPreset(state.preset);
  }

  /* ---------------- methods ---------------- */
  function methodStatus(id) {
    const m = method(id);
    if (m.runs.includes('browser')) {
      const ok = id === 'vae' ? window.MSVae.supported() : (window.GTPipeline ? window.GTPipeline.supported() : { ok: false, reason: 'Not loaded.' });
      return ok.ok ? { cls: 'ok', text: 'In your browser' } : { cls: 'off', text: 'Unavailable here', reason: ok.reason };
    }
    if (state.route === 'hf' && m.runs.includes('hf')) {
      const rt = window.MSHf.runtime[id];
      if (rt && rt.stage !== 'RUNNING' && rt.stage !== 'UNKNOWN') return { cls: 'warn', text: 'Space ' + rt.stage.toLowerCase(), reason: window.MSHf.spec(id).space + ' is ' + rt.stage.toLowerCase() + ' on Hugging Face.' };
      return { cls: 'ok', text: 'Hugging Face', reason: 'Runs on the public ' + window.MSHf.spec(id).space + ' Space: ' + window.MSHf.spec(id).note + '.' };
    }
    const S = window.MSServer;
    if (S.status === 'online') {
      const h = S.health.models && S.health.models[id];
      if (h && h.ready) return { cls: 'ok', text: (h.detail || '').startsWith('mock') ? 'Server (mock)' : 'On GPU server' };
      return { cls: 'warn', text: h ? 'Server: not ready' : 'Not on this server', reason: h && h.reason };
    }
    return { cls: 'off', text: 'Needs GPU server' };
  }

  function setRoute(route) {
    if (!['hf', 'server'].includes(route) || route === state.route) return;
    state.route = route;
    try { localStorage.setItem(ROUTE_STORE, route); } catch (e) { /* private mode */ }
    if (route === 'hf') window.MSHf.check();
    syncSelection();
    renderRemote();
  }

  function renderRoute() {
    $$('.route-seg [data-route]').forEach((b) => {
      const on = b.dataset.route === state.route;
      b.setAttribute('aria-checked', String(on));
      b.tabIndex = on ? 0 : -1;
    });
    const m = state.method;
    if (!isServerMethod(m)) return;
    const note = state.route === 'hf'
      ? `On the public ${window.MSHf.spec(m).space} Space: ${window.MSHf.spec(m).note}.`
      : (window.MSServer.status === 'online' ? `On ${window.MSServer.host}, with every setting from the team's presets.` : 'Connect the team\'s GPU server first (button at the top).');
    $('#routeNote').textContent = note;
  }

  function buildMethods() {
    const host = $('#methods');
    host.innerHTML = '';
    CFG.methods.forEach((m) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'method';
      b.setAttribute('role', 'radio');
      b.dataset.method = m.id;
      b.innerHTML = `<span class="swatch s${SLOT[m.id]}" aria-hidden="true"></span>
        <span class="method-main"><span class="method-name">${m.label}${m.kind === 'baseline' ? ' <em>baseline</em>' : ''}</span>
        <span class="method-tag">${m.tagline}</span></span><span class="status" data-status></span>`;
      b.addEventListener('click', () => { state.method = m.id; syncSelection(); });
      b.addEventListener('keydown', (e) => {
        const ix = CFG.methods.findIndex((x) => x.id === m.id);
        const d = e.key === 'ArrowDown' || e.key === 'ArrowRight' ? 1 : e.key === 'ArrowUp' || e.key === 'ArrowLeft' ? -1 : 0;
        if (!d) return;
        e.preventDefault();
        const next = CFG.methods[(ix + d + CFG.methods.length) % CFG.methods.length];
        state.method = next.id;
        syncSelection();
        $(`[data-method="${next.id}"]`).focus();
      });
      host.appendChild(b);
    });
  }

  function renderMethods() {
    $$('#methods .method').forEach((b) => {
      const on = b.dataset.method === state.method;
      b.setAttribute('aria-checked', String(on));
      b.tabIndex = on ? 0 : -1;
      const s = methodStatus(b.dataset.method);
      const el = $('[data-status]', b);
      el.className = 'status ' + s.cls;
      el.textContent = s.text;
      b.title = s.reason || '';
    });
    $('#optsVae').hidden = state.method !== 'vae';
    $('#optsPrompt').hidden = !isServerMethod(state.method);
    renderRoute();
    if (isServerMethod(state.method) && state.route === 'hf' && !window.MSHf.runtime[state.method]) window.MSHf.check();
  }

  /* ---------------- clips ---------------- */
  function buildDemoChips() {
    const host = $('#demoChips');
    host.innerHTML = '';
    if (!state.manifest) { host.innerHTML = '<p class="fine">Demo clips could not be loaded.</p>'; return; }
    state.manifest.sources.forEach((s) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'chip demo-chip';
      b.setAttribute('role', 'radio');
      b.setAttribute('aria-checked', 'false');
      b.dataset.source = s.id;
      b.innerHTML = `<i class="gdot g-${s.genre}" aria-hidden="true"></i>${genre(s.genre).label}`;
      b.title = `${s.title} (${s.seconds} s, GTZAN)`;
      b.addEventListener('click', () => loadDemo(s.id));
      host.appendChild(b);
    });
  }

  async function loadDemo(id) {
    const s = state.manifest.sources.find((x) => x.id === id);
    if (state.clip && state.clip.demo === s) return;
    try {
      setBusy('Loading the demo clip', 0);
      const blob = await (await fetch(s.audio)).blob();
      const file = new File([blob], `${s.id}-excerpt.mp3`, { type: 'audio/mpeg' });
      const buffer = await decodeBlob(blob);
      await setClip({ kind: 'demo', name: `${genre(s.genre).label} excerpt`, file, url: s.audio, buffer, demo: s, genre: s.genre });
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function loadUpload(file) {
    if (!file) return;
    if (file.size > 60 * 1024 * 1024) { toast('That file is over 60 MB. Trim it to a short clip first.'); return; }
    try {
      setBusy('Decoding your clip', 0);
      const full = await decodeBlob(file);
      const cut = bufferSlice(full, CFG.limits.max_seconds);
      const blob = window.GTExport.toWav(cut);
      const name = file.name.replace(/\.[^.]+$/, '');
      const wavFile = new File([blob], slug(name) + '.wav', { type: 'audio/wav' });
      await setClip({ kind: 'upload', name, file: wavFile, url: URL.createObjectURL(blob), buffer: cut, fullSeconds: full.duration });
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function setClip(c) {
    if (state.clip && state.clip.kind === 'upload') URL.revokeObjectURL(state.clip.url);
    state.takes.filter((t) => t.kind === 'live').forEach((t) => URL.revokeObjectURL(t.url));
    if (state.clip && state.clip.midiJob) state.clip.midiJob.dispose();
    c.id = 'clip' + (++clipCounter);
    c.duration = c.buffer.duration;
    state.clip = c;
    state.takes = [];
    state.current = null;
    state.moved = null;
    state.ab = 'original';
    if (c.demo) {
      Object.entries(c.demo.outputs).forEach(([m, byTarget]) => Object.entries(byTarget).forEach(([t, url]) => {
        state.takes.push({ key: `${m}|${t}|gallery`, clipId: c.id, method: m, target: t, preset: null, url, kind: 'gallery', ext: 'mp3' });
      }));
      if (state.target === c.genre) {
        state.target = CFG.genres.find((g) => g.id !== c.genre).id;
        wheel.setGenre(state.target);
      }
    }
    $$('#demoChips .demo-chip').forEach((b) => b.setAttribute('aria-checked', String(c.demo && b.dataset.source === c.demo.id)));
    $('#clipCard').hidden = false;
    $('#clipName').textContent = c.name;
    $('#clipMeta').textContent = c.kind === 'demo'
      ? `${mmss(c.duration)} · GTZAN excerpt · pre-rendered takes from all three models`
      : `${mmss(c.duration)}${c.fullSeconds > c.duration + 0.5 ? ` used of ${mmss(c.fullSeconds)}` : ''} · stays on this device unless you use a server model`;
    drawWave();
    $('#detected').hidden = true;
    state.owner = 'studio';
    syncSelection();
    analyse(c); // independent of the player: never wait for the audio element first
    try { await player.setSource(c.url, { label: 'Original', restart: true }); }
    catch (e) { toast(e.message); }
  }

  function clearClip() {
    if (!state.clip) return;
    player.pause();
    if (state.clip.kind === 'upload') URL.revokeObjectURL(state.clip.url);
    if (state.clip.midiJob) state.clip.midiJob.dispose();
    state.takes.filter((t) => t.kind === 'live').forEach((t) => URL.revokeObjectURL(t.url));
    state.clip = null;
    state.takes = [];
    state.current = null;
    state.moved = null;
    $('#clipCard').hidden = true;
    $$('#demoChips .demo-chip').forEach((b) => b.setAttribute('aria-checked', 'false'));
    player.setSource(null);
    syncSelection();
  }

  /* VAE analysis in the background: detected genre + the clip's point in style space. */
  function analyse(c) {
    if (!window.MSVae.supported().ok) return;
    c.analysisError = null;
    c.analysing = window.MSVae.analyse(c.id, c.buffer, (stage, f) => {
      if (!state.busy && state.clip === c) showMiniStatus(stage.startsWith('Loading model') ? `Loading the VAE (${Math.round(f * 100)}%)` : 'The VAE is listening…');
    }).then((a) => {
      c.analysis = a;
      if (state.clip !== c) return a;
      showMiniStatus('');
      renderDetected();
      renderMap();
      return a;
    }).catch((e) => {
      console.warn('VAE analysis failed:', e);
      c.analysisError = e.message || String(e);
      if (state.clip === c) {
        showMiniStatus('The VAE could not load (' + c.analysisError + '). Transform retries.');
        toast('VAE: ' + c.analysisError, 6000);
      }
      throw e;
    });
    c.analysing.catch(() => {});
  }

  function showMiniStatus(text) {
    $('#runWhere').dataset.mini = text;
    if (!state.busy) renderRun();
  }

  function renderDetected() {
    const c = state.clip;
    if (!c || !c.analysis) return;
    const genres = window.MSVae.info.genres;
    const rows = CFG.genres.map((g) => ({ label: g.label, value: c.analysis.probs[genres.indexOf(g.id)], highlight: c.genre === g.id }));
    window.MSCharts.bars($('#detectedBars'), rows, { title: 'Genre probabilities from the VAE style classifier' });
    $('#detectedNote').textContent = c.genre ? ` The white bar is the clip's real genre (${genre(c.genre).label}).` : '';
    $('#detected').hidden = false;
  }

  /* ---------------- style map ---------------- */
  function vaeTargetIndex() {
    const meta = state.vaeMeta;
    const gi = meta.genres.indexOf(state.target);
    return { gi, example: $('#vaeStyle').value === 'average' ? null : meta.default_example[gi] };
  }

  function renderMap() {
    const meta = state.vaeMeta;
    if (!meta) return;
    const { gi, example } = vaeTargetIndex();
    const targetPoint = example == null ? meta.pca.centroids[gi] : meta.pca.examples[gi][example];
    const s = preset(state.preset).strength;
    const a = state.clip && state.clip.analysis;
    const point = a ? a.point : null;
    // The PCA projection is affine, so the moved point is the same mix of the projected points.
    const moved = point ? [(1 - s) * point[0] + s * targetPoint[0], (1 - s) * point[1] + s * targetPoint[1]] : null;
    const genresByMeta = meta.genres.map((id) => ({ id, label: genre(id).label }));
    window.MSCharts.styleMap($('#styleMap'), {
      genres: genresByMeta, examples: meta.pca.examples, centroids: meta.pca.centroids, defaultExample: meta.default_example,
      target: state.target, point, moved, targetPoint, strength: s,
    });
  }

  /* ---------------- selection → current take ---------------- */
  function takeKey(m, t, p, variant) { return `${m}|${t}|${p}|${variant || ''}`; }
  function variantFor(m) {
    if (m === 'vae') return $('#vaeStyle').value + ':' + $('#vaeQuality').value;
    return isServerMethod(m) ? state.route : '';
  }

  function findTake() {
    const live = state.takes.find((t) => t.kind === 'live' && t.key === takeKey(state.method, state.target, state.preset, variantFor(state.method)));
    if (live) return live;
    return state.takes.find((t) => t.kind === 'gallery' && t.method === state.method && t.target === state.target) || null;
  }

  function syncSelection() {
    wheel.setGenre(state.target);
    wheel.setPreset(state.preset);
    const t = state.clip ? findTake() : null;
    if (t !== state.current) {
      state.current = t;
      if (state.ab === 'styled') listen();
    }
    if (!t && state.ab === 'styled') setAB('original');
    renderMethods();
    renderTakes();
    renderRun();
    renderAB();
    renderMap();
    applyTheme();
  }

  /* ---------------- A/B + transport ---------------- */
  async function listen() {
    state.owner = 'studio';
    const c = state.clip;
    if (!c) return;
    const styled = state.ab === 'styled' && state.current;
    try {
      await player.setSource(styled ? state.current.url : c.url, { label: styled ? takeLabel(state.current) : 'Original' });
    } catch (e) { toast(e.message); }
  }

  function setAB(ab) {
    if (ab === 'styled' && !state.current) { toast('No styled take for this choice yet: press Transform.'); return; }
    state.ab = ab;
    listen();
    renderAB();
    applyTheme();
  }

  function renderAB() {
    $$('.ab [data-ab]').forEach((b) => {
      b.setAttribute('aria-checked', String(b.dataset.ab === state.ab));
      if (b.dataset.ab === 'styled') b.disabled = !state.current;
    });
    const heard = state.ab === 'styled' && state.current;
    // Small label on top, big label below.
    wheel.setCenter(heard ? method(state.current.method).short : 'Hearing', heard ? genre(state.current.target).label : 'Original');
    $('#playBtn').disabled = !state.clip;
    $('#seek').disabled = !state.clip;
  }

  function renderTransport(s) {
    const p = s || { playing: player.playing, time: player.time, duration: player.duration, label: '' };
    $('#playBtn').classList.toggle('is-playing', p.playing);
    $('#playBtn').setAttribute('aria-label', p.playing ? 'Pause' : 'Play');
    $('#tNow').textContent = mmss(p.time);
    $('#tDur').textContent = mmss(p.duration);
    if (s) $('#tNowLabel').textContent = s.label || '—';
    if (!seeking && p.duration) $('#seek').value = String(Math.round((p.time / p.duration) * 1000));
    drawWaveProgress(p.duration ? p.time / p.duration : 0);
  }

  /* ---------------- waveform ---------------- */
  let peaks = null;
  function drawWave() {
    const cv = $('#wave');
    const b = state.clip.buffer;
    const W = 300, N = 120;
    peaks = new Float32Array(N);
    const ch = b.getChannelData(0), step = Math.floor(ch.length / N) || 1;
    for (let i = 0; i < N; i++) {
      let m = 0;
      for (let j = i * step; j < Math.min(ch.length, (i + 1) * step); j += 8) m = Math.max(m, Math.abs(ch[j]));
      peaks[i] = m;
    }
    const mx = Math.max(...peaks) || 1;
    for (let i = 0; i < N; i++) peaks[i] /= mx;
    cv.width = W * 2;
    cv.height = 112;
    drawWaveProgress(0);
  }
  function drawWaveProgress(f) {
    const cv = $('#wave');
    if (!peaks || !cv) return;
    const g = cv.getContext('2d');
    const W = cv.width, H = cv.height, N = peaks.length, bw = W / N;
    g.clearRect(0, 0, W, H);
    const css = getComputedStyle(document.documentElement);
    for (let i = 0; i < N; i++) {
      const h = Math.max(4, peaks[i] * (H - 8));
      g.fillStyle = i / N <= f ? css.getPropertyValue('--accent').trim() || '#2ee59d' : 'rgba(255,255,255,0.22)';
      g.fillRect(i * bw + 1, (H - h) / 2, Math.max(1, bw - 3), h);
    }
  }

  /* ---------------- takes ---------------- */
  function takeLabel(t) {
    const short = t.variant === 'hf' || t.base ? window.MSHf.spec(t.method).short : method(t.method).short;
    return `${genre(t.target).label} · ${short}${t.preset ? ' · ' + preset(t.preset).label : ''}`;
  }

  function renderTakes() {
    const host = $('#takes');
    host.innerHTML = '';
    if (!state.clip) {
      host.innerHTML = '<li class="takes-empty">Pick a clip, a genre and a method, then press Transform. Demo clips come with the team\'s pre-rendered outputs.</li>';
      return;
    }
    const takes = state.takes.slice().sort((a, b) => (a.kind === b.kind ? 0 : a.kind === 'live' ? -1 : 1));
    const shown = takes.filter((t) => t.kind === 'live' || t.target === state.target);
    if (!shown.length) {
      host.innerHTML = `<li class="takes-empty">No takes toward ${genre(state.target).label} yet. Press Transform.</li>`;
      return;
    }
    shown.forEach((t) => {
      const li = document.createElement('li');
      li.className = 'take' + (t === state.current ? ' is-current' : '');
      li.innerHTML = `<button type="button" class="take-play" aria-label="Listen to ${takeLabel(t)}">
          <span class="swatch s${SLOT[t.method]}" aria-hidden="true"></span>
          <span class="take-main"><span class="take-name">${takeLabel(t)}</span>
          <span class="take-meta">${t.kind === 'gallery' ? 'pre-rendered by the team' : (t.where || 'live') + (t.seconds ? ` · ${t.seconds.toFixed(1)} s` : '')}</span></span>
        </button>
        <a class="icon-btn take-dl" aria-label="Download ${takeLabel(t)}" title="Download"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4.5V15M7.5 10.5 12 15l4.5-4.5"/><path d="M4.5 16.5v1a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-1"/></svg></a>`;
      $('.take-play', li).addEventListener('click', () => {
        state.method = t.method;
        state.target = t.target;
        if (t.preset) state.preset = t.preset;
        syncSelection();
        state.current = t;
        state.ab = 'styled';
        listen().then(() => { if (!player.playing) player.play(); });
        renderTakes();
        renderAB();
        applyTheme();
      });
      const a = $('.take-dl', li);
      a.href = t.url;
      a.download = `${slug(state.clip.name)}_mindscape-${t.method}-${t.target}${t.preset ? '-' + t.preset : ''}.${t.ext || 'wav'}`;
      li.appendChild(a);
      host.appendChild(li);
    });
  }

  /* ---------------- run ---------------- */
  function runPlan() {
    const m = state.method;
    if (!state.clip) return { label: 'Choose a clip', disabled: true, where: 'Upload a clip or pick a demo clip to start.' };
    const s = methodStatus(m);
    const what = `Transform to ${genre(state.target).label}`;
    if (method(m).runs.includes('browser')) {
      if (s.cls !== 'ok') return { label: what, disabled: true, where: s.reason };
      const note = m === 'vae'
        ? (window.MSVae.info ? 'Runs on this device · nothing is uploaded' : 'Runs on this device · first run downloads the model (32 MB) · nothing is uploaded')
        : 'Runs on this device · downloads the transcription model and instrument samples · nothing is uploaded';
      return { label: what, where: note };
    }
    if (state.route === 'hf') {
      const sp = window.MSHf.spec(m);
      return { label: what, where: `Sends the clip to Hugging Face (${sp.space}) · usually 1–3 min · uses ${window.MSHf.hasToken ? 'your' : 'the free'} GPU quota` };
    }
    if (s.cls === 'ok') return { label: what, where: `Sends the clip to ${window.MSServer.host} to run on its GPU` };
    const gallery = state.takes.some((t) => t.kind === 'gallery' && t.method === m);
    return { label: 'Connect a GPU server', connect: true, where: gallery ? 'Pre-rendered takes for this demo clip are in the list below, or switch Run on to Hugging Face.' : `Connect a GPU server, or switch Run on to Hugging Face.` };
  }

  function renderRun() {
    const plan = runPlan();
    const btn = $('#runBtn');
    $('#runLabel').textContent = state.busy ? state.busy : plan.label;
    btn.disabled = !!state.busy || !!plan.disabled;
    btn.dataset.connect = plan.connect ? '1' : '';
    const mini = $('#runWhere').dataset.mini;
    $('#runWhere').textContent = mini || plan.where || '';
    $('#privacy').textContent = 'Uploads stay in your browser for the VAE and the MIDI baseline. ACE-Step and MusicGen send the clip to Hugging Face, or to the GPU server you connect, only when you press Transform.';
  }

  function setBusy(label, fraction) {
    state.busy = label || false;
    const prog = $('#progress');
    prog.hidden = !label;
    if (label) {
      $('#progressFill').style.width = Math.round((fraction || 0) * 100) + '%';
      $('#progressText').textContent = label + (fraction ? ` · ${Math.round(fraction * 100)}%` : '');
    }
    wheel.setProgress(label ? fraction || 0 : null);
    renderRun();
  }

  async function run() {
    const plan = runPlan();
    if (plan.connect) { openServerDialog(); return; }
    if (plan.disabled || state.busy) return;
    const c = state.clip, m = state.method, target = state.target, p = state.preset;
    const variant = variantFor(m);
    const t0 = performance.now();
    const stage = (label, f) => setBusy(label, f);
    try {
      let url, blob, where, ext = 'wav', base = false;
      if (m === 'vae') {
        stage('Loading the VAE', 0);
        if (!c.analysis) {
          if (!c.analysing || c.analysisError) { showMiniStatus(''); analyse(c); }
          await c.analysing;
        }
        const { example } = vaeTargetIndex();
        const out = await window.MSVae.render(c.id, {
          target, strength: Number(method('vae').params[p].style_mix), example, iterations: Number($('#vaeQuality').value),
        }, (s, f) => stage(s === 'Vocoder' ? 'Vocoder (Griffin-Lim)' : s, f));
        blob = window.GTExport.toWav(monoBuffer(out.wav, out.sampleRate));
        state.moved = out;
        where = 'in your browser';
      } else if (m === 'midi') {
        if (!c.midiJob) c.midiJob = window.GTPipeline.create(c.file, { onProgress: (s, f) => stage(s, f) });
        await c.midiJob.ready;
        const out = await c.midiJob.render(target, p, (s, f) => stage(s, f));
        blob = await (await fetch(out.url)).blob();
        where = 'in your browser';
      } else if (variant === 'hf') {
        const prompt = $('#promptText').value.trim();
        const seconds = window.MSHf.spec(m).seconds; // MusicGen's Space only uses the first 15 s: send no more
        const wav = window.GTExport.toWav(seconds ? bufferSlice(c.buffer, seconds) : c.buffer);
        const out = await window.MSHf.transform(wav, slug(c.name) + '.wav', { model: m, target, preset: p, prompt }, (s, f) => stage(s, f));
        blob = out.blob;
        ext = out.ext;
        where = 'on Hugging Face';
      } else {
        const prompt = $('#promptText').value.trim();
        const out = await window.MSServer.transform(c.file, c.file.name, { model: m, target, preset: p, prompt }, (s, f) => stage(s, f));
        blob = out.blob;
        where = 'on ' + window.MSServer.host;
        base = m === 'ace-step-lora' && !!out.detail && out.detail.adapter === null; // server has no LoRA for this genre
      }
      if (state.clip !== c) return; // the clip changed while running
      url = URL.createObjectURL(blob);
      const key = takeKey(m, target, p, variant);
      const old = state.takes.find((t) => t.key === key);
      if (old) { URL.revokeObjectURL(old.url); state.takes.splice(state.takes.indexOf(old), 1); }
      const take = { key, clipId: c.id, method: m, target, preset: p, variant, base, url, blob, kind: 'live', where, ext, seconds: (performance.now() - t0) / 1000 };
      state.takes.unshift(take);
      state.method = m; state.target = target; state.preset = p;
      state.current = take;
      state.ab = 'styled';
      setBusy(false);
      syncSelection();
      await listen();
      if (!player.playing) player.play();
      toast(`${takeLabel(take)} is ready.`);
    } catch (e) {
      console.error(e);
      setBusy(false);
      toast(e.message || String(e), 6000);
    }
  }

  /* ---------------- "where models run" dialog ---------------- */
  let dialogPane = null;
  function openServerDialog(pane) {
    const d = $('#serverDialog');
    $('#serverUrl').value = window.MSServer.url;
    $('#serverKey').value = window.MSServer.key;
    $('#hfToken').value = '';
    $('#hfToken').placeholder = window.MSHf.hasToken ? 'Token saved (type a new one to replace it)' : 'hf_…';
    dialogPane = pane || state.route;
    if (dialogPane === 'hf') window.MSHf.check();
    renderRemote();
    d.showModal();
  }

  function renderRemote() {
    const pane = dialogPane || state.route;
    $$('#dialogRouteSeg [data-route]').forEach((b) => {
      const on = b.dataset.route === pane;
      b.setAttribute('aria-checked', String(on));
      b.tabIndex = on ? 0 : -1;
    });
    $$('#serverDialog .route-pane').forEach((p) => { p.hidden = p.dataset.pane !== pane; });
    const H = window.MSHf;
    $('#hfForget').disabled = !H.hasToken;
    const box = $('#hfStatus');
    box.innerHTML = `<p>${state.route === 'hf' ? '<b>In use.</b> ' : ''}${H.hasToken ? 'Your Hugging Face token is saved: your own GPU quota is used.' : 'No token: anonymous free quota.'}</p><ul>`
      + Object.keys(CFG.hf.models).map((id) => {
        const rt = H.runtime[id];
        const stage = rt ? rt.stage : 'checking';
        const cls = stage === 'RUNNING' ? 'ok' : stage === 'checking' || stage === 'UNKNOWN' ? '' : 'warn';
        return `<li><span class="status ${cls}">${stage.toLowerCase()}</span> ${method(id).short} · ${H.spec(id).space}</li>`;
      }).join('') + '</ul>';
    renderServerStatus();
  }

  function renderServerStatus() {
    const S = window.MSServer;
    const chip = $('#serverChip');
    const ready = S.health && S.health.models ? Object.values(S.health.models).filter((m) => m.ready).length : 0;
    if (state.route === 'hf') {
      chip.dataset.status = 'online';
      $('#serverChipText').textContent = 'Models: Hugging Face';
    } else {
      chip.dataset.status = S.status;
      $('#serverChipText').textContent = {
        off: 'Models: GPU server off', checking: 'GPU server: checking…', error: 'GPU server: unreachable',
        online: `GPU server: ${ready} model${ready === 1 ? '' : 's'} ready`,
      }[S.status];
    }
    const box = $('#serverStatus');
    if (S.status === 'online') {
      box.innerHTML = '<p><b>Connected</b> to ' + S.host + '</p><ul>' + Object.entries(S.health.models).map(([id, h]) =>
        `<li><span class="status ${h.ready ? 'ok' : 'warn'}">${h.ready ? 'ready' : 'not ready'}</span> ${method(id) ? method(id).label : id}${h.detail ? ' · ' + h.detail : ''}${!h.ready && h.reason ? ' · ' + h.reason : ''}</li>`).join('') + '</ul>';
    } else if (S.status === 'error') {
      box.innerHTML = `<p class="err">${(S.health && S.health.error) || 'Could not connect.'}</p>`;
    } else if (S.status === 'checking') {
      box.textContent = 'Checking…';
    } else {
      box.textContent = 'Not connected. The VAE, the MIDI baseline and the gallery work without a server.';
    }
    renderMethods();
    renderRun();
  }

  function bindRouteSeg(seg, onPick) {
    $$('[data-route]', seg).forEach((b) => {
      b.addEventListener('click', () => onPick(b.dataset.route));
      b.addEventListener('keydown', (e) => {
        if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key)) return;
        e.preventDefault();
        const next = b.dataset.route === 'hf' ? 'server' : 'hf';
        onPick(next);
        $(`[data-route="${next}"]`, seg).focus();
      });
    });
  }

  /* ---------------- events ---------------- */
  let seeking = false;
  function bind() {
    window.addEventListener('hashchange', route);
    $('#fileInput').addEventListener('change', (e) => { loadUpload(e.target.files[0]); e.target.value = ''; });
    const dz = $('#dropzone');
    ['dragenter', 'dragover'].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add('is-drag'); }));
    ['dragleave', 'drop'].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove('is-drag'); }));
    dz.addEventListener('drop', (e) => { const f = e.dataTransfer.files && e.dataTransfer.files[0]; if (f) loadUpload(f); });
    $('#clipClear').addEventListener('click', clearClip);
    $('#runBtn').addEventListener('click', run);
    $('#playBtn').addEventListener('click', async () => { if (state.owner !== 'studio') { await listen(); } player.toggle(); });
    $$('.ab [data-ab]').forEach((b) => b.addEventListener('click', () => setAB(b.dataset.ab)));
    const seek = $('#seek');
    seek.addEventListener('input', () => { seeking = true; player.seek((Number(seek.value) / 1000) * player.duration); });
    seek.addEventListener('change', () => { seeking = false; });
    $('#vaeStyle').addEventListener('change', syncSelection);
    $('#vaeQuality').addEventListener('change', syncSelection);
    $('#serverChip').addEventListener('click', () => openServerDialog());
    $('#serverConnect').addEventListener('click', async () => {
      const h = await window.MSServer.connect($('#serverUrl').value, $('#serverKey').value);
      if (h && !h.error) setRoute('server');
    });
    $('#serverDisconnect').addEventListener('click', () => { window.MSServer.disconnect(); setRoute('hf'); });
    window.MSServer.onChange(renderServerStatus);
    bindRouteSeg($('#routeSeg'), (r) => {
      setRoute(r);
      if (r === 'server' && window.MSServer.status !== 'online') openServerDialog('server');
    });
    bindRouteSeg($('#dialogRouteSeg'), (r) => { dialogPane = r; if (r === 'hf') window.MSHf.check(); renderRemote(); });
    $('#hfUse').addEventListener('click', () => {
      const t = $('#hfToken').value.trim();
      if (t) window.MSHf.setToken(t);
      setRoute('hf');
      $('#serverDialog').close();
      toast(`ACE-Step and MusicGen now run on Hugging Face${window.MSHf.hasToken ? ' with your token' : ''}.`);
    });
    $('#hfForget').addEventListener('click', () => { window.MSHf.setToken(''); $('#hfToken').value = ''; $('#hfToken').placeholder = 'hf_…'; });
    $('#serverDialog').addEventListener('close', () => { dialogPane = null; });
    window.MSHf.onChange(() => { renderRemote(); });
    $('#hfAceLink').href = window.MSHf.spaceUrl('ace-step-lora');
    $('#hfMusicgenLink').href = window.MSHf.spaceUrl('musicgen');
    $('#hfTokensLink').href = CFG.hf.tokens;
    $('#colabLink').href = CFG.colab;
    $$('[data-repo]').forEach((a) => { a.href = repoUrl(a.dataset.repo); a.target = '_blank'; a.rel = 'noopener'; });

    player.on('state', (s) => renderTransport(s));
    player.on('time', (s) => renderTransport(s));
    document.addEventListener('keydown', (e) => {
      if (e.code !== 'Space' || e.repeat) return;
      const t = e.target;
      if (t.closest && t.closest('input, textarea, select, button, a, [role="radio"], [role="button"], dialog')) return;
      if (!state.clip && state.owner === 'studio') return;
      e.preventDefault();
      player.toggle();
    });
    DESKTOP_MQ.addEventListener('change', () => renderMap());
  }

  /* Audio level → background + wheel glow. */
  function meter() {
    const v = player.playing ? window.MSAudio.level() : 0;
    window.MSBackground.setLevel(v);
    if (wheel) wheel.setLevel(v);
    requestAnimationFrame(meter);
  }

  /* Re-check the server every 20 s while connected (models load slowly). */
  function poll() {
    setInterval(() => { if (window.MSServer.url && !state.busy) window.MSServer.check(); }, 20000);
  }

  async function loadJson(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(url + ': ' + r.status);
    return r.json();
  }

  async function init() {
    buildWheel();
    buildMethods();
    bind();
    route();
    renderRun();
    renderAB();
    applyTheme();
    const [manifest, metrics, meta] = await Promise.allSettled([
      loadJson('demo/manifest.json' + QS), loadJson('demo/metrics.json' + QS), loadJson('models/vae/vae_meta.json' + QS),
    ]);
    state.manifest = manifest.status === 'fulfilled' ? manifest.value : null;
    state.metrics = metrics.status === 'fulfilled' ? metrics.value : null;
    state.vaeMeta = meta.status === 'fulfilled' ? meta.value : null;
    if (!state.manifest && location.protocol === 'file:') toast('Serve the site over http (python -m http.server in site/) to load the demo and the models.', 8000);
    buildDemoChips();
    renderMap();
    window.MSViews.init({
      manifest: state.manifest, metrics: state.metrics, cfg: CFG, player,
      owner: () => state.owner, onOwn: (o) => { state.owner = o; },
    });
    renderRemote();
    if (window.MSServer.url) window.MSServer.check();
    poll();
    requestAnimationFrame(meter);
    window.MSDebug = { state, player, setRoute };
  }

  init();
})();
