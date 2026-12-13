/* Mindscape site: routing and the Studio (clip × target × strength × model → takes).
   The VAE runs live in the browser on any clip. ACE-Step + LoRA, MusicGen and the Orchestra GPT play the examples
   the team rendered (demo clips only): turning the wheel plays that model's example for the chosen genre.
   With the Mindscape app running on this computer (js/local.js), every model it has ready runs live on the
   visitor's GPU instead, on any clip; the VAE can then run in the browser or on the GPU (PyTorch, best.pt).
   A model with "targets" in config.js (the Orchestra GPT: classical) only goes to those genres.
   Vocabulary and rules: docs/engineering/CONSTITUTION.md. Data: js/config.js, demo/manifest.json. */
(function () {
  'use strict';

  const CFG = window.MS_CONFIG;
  const QS = (document.currentScript && new URL(document.currentScript.src).search) || ''; // ?v=<deploy>
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const DESKTOP_MQ = window.matchMedia('(min-width: 1100px)'); // must match css/style.css
  const VIEWS = ['studio', 'compare', 'models', 'results', 'about'];
  const SLOT = { vae: 1, 'ace-step-lora': 2, musicgen: 3, 'orchestra-gpt': 4, reference: 0 };
  const player = window.MSPlayer;

  const genre = (id) => CFG.genres.find((g) => g.id === id);
  const method = (id) => CFG.methods.find((m) => m.id === id);
  const preset = (id) => CFG.presets.find((p) => p.id === id);
  /* A model that runs here (the VAE in the browser, or any model the Mindscape app has ready on this
     computer's GPU) vs one that only has the team's pre-rendered examples. */
  const local = window.MSLocal;
  const inBrowser = (id) => method(id).runs.includes('browser');
  const onGpu = (id) => local.ready(id);
  const isLive = (id) => inBrowser(id) || onGpu(id);
  const isExamples = (id) => !isLive(id);
  /* Where a live model runs now: the VAE stays in the browser unless the visitor picks the GPU. */
  const runsOnGpu = (id) => onGpu(id) && (!inBrowser(id) || $('#vaeWhere').value === 'gpu');
  const hasStrength = (id) => Object.keys(method(id).params || {}).length > 0;
  const noLora = (id) => id === 'ace-step-lora' && /no LoRA/i.test((local.model(id) || {}).detail || '');
  const targetsOf = (id) => method(id).targets || CFG.genres.map((g) => g.id);
  /* Demo clips that have this model's examples (all four for ACE-Step and MusicGen). */
  const sourcesFor = (id) => (state.manifest ? state.manifest.sources.filter((s) => s.outputs && s.outputs[id]) : []);

  const state = {
    view: 'studio',
    clip: null,          // { id, kind, name, file, url, buffer, duration, demo, genre, analysis, analysing }
    target: 'jazz',
    preset: 'balanced',
    method: 'vae',
    ab: 'original',
    takes: [],           // { key, clipId, method, target, preset, variant, url, blob, kind: live|gallery|reference, seconds, ext }
    current: null,       // the take heard as "Styled"
    busy: false,
    owner: 'studio',
    manifest: null,
    vaeMeta: null,
    moved: null,         // { point, moved, target } from the last VAE render
    lastDemo: null,      // id of the last demo clip, reused when an examples model needs one
  };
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
      onGenre: (id) => {
        state.target = id;
        syncSelection();
        if (!isExamples(state.method)) return;
        if (state.clip && id !== state.clip.genre && !targetsOf(state.method).includes(id)) {
          toast(`${method(state.method).short} only goes to ${targetsOf(state.method).map((g) => genre(g).label).join(', ')}. Turn the wheel there, or pick another model.`, 5000);
        }
        playExample();
      },
      onPreset: (id) => { state.preset = id; syncSelection(); },
      onCenter: () => setAB(state.ab === 'styled' ? 'original' : 'styled'),
    });
    wheel.setGenre(state.target, true);
    wheel.setPreset(state.preset);
  }

  /* Examples models: the wheel is the player. The clip's own genre plays the original. */
  async function playExample() {
    if (!state.clip) return;
    state.ab = state.current ? 'styled' : 'original';
    await listen();
    renderAB();
    applyTheme();
    if (!player.playing) player.play();
  }

  /* ---------------- models ---------------- */
  function methodStatus(id) {
    if (runsOnGpu(id)) {
      return { cls: 'ok', text: 'On your GPU', reason: `Runs in the Mindscape app on ${local.gpu || 'this computer'}${noLora(id) ? ' · base model, without the team\'s LoRA' : ''}.` };
    }
    if (isLive(id)) {
      const ok = window.MSVae.supported();
      return ok.ok ? { cls: 'ok', text: 'In your browser' } : { cls: 'off', text: 'Unavailable here', reason: ok.reason };
    }
    const n = sourcesFor(id).length || 'the';
    const to = method(id).targets ? ` toward ${method(id).targets.map((g) => genre(g).label).join(', ')}` : ': one example per direction';
    return { cls: 'ok', text: 'Team examples', reason: `Rendered by the team on ${n} demo clips${to}.` };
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
        <span class="method-main"><span class="method-name">${m.label}</span>
        <span class="method-tag">${m.tagline}</span></span><span class="status" data-status></span>`;
      b.addEventListener('click', () => selectMethod(m.id));
      b.addEventListener('keydown', (e) => {
        const ix = CFG.methods.findIndex((x) => x.id === m.id);
        const d = e.key === 'ArrowDown' || e.key === 'ArrowRight' ? 1 : e.key === 'ArrowUp' || e.key === 'ArrowLeft' ? -1 : 0;
        if (!d) return;
        e.preventDefault();
        const next = CFG.methods[(ix + d + CFG.methods.length) % CFG.methods.length];
        selectMethod(next.id);
        $(`[data-method="${next.id}"]`).focus();
      });
      host.appendChild(b);
    });
  }

  /* A model's one-line description; on the GPU it is no longer "the team's examples". */
  function tagline(id) {
    const t = method(id).tagline;
    if (!onGpu(id) || inBrowser(id)) return t;
    const base = t.replace(/ · the team's examples$/, '');
    return noLora(id) ? base.replace(/, fine-tuned with genre LoRAs/, '') + ' · base model (no LoRA)' : base;
  }

  /* The vocoder the app's VAE uses: BigVGAN when the installer downloaded it, else Griffin-Lim. */
  const vocoderOnGpu = () => (/bigvgan/i.test((local.model('vae') || {}).detail || '') ? 'BigVGAN' : 'Griffin-Lim');

  /* What the app runs for this model, in one line (the Studio's model options). */
  function gpuNote(id) {
    const m = local.model(id) || {};
    const where = `Runs in the Mindscape app on ${local.gpu || 'this computer'}: the clip goes to this computer only.`;
    if (id === 'ace-step-lora') return `${where} ACE-Step 1.5 turbo, Cover task${noLora(id) ? ', without the team\'s LoRA (not installed): the base model' : ' with the team\'s LoRA'}. The strength ring sets how closely it follows the clip.`;
    if (id === 'musicgen') return `${where} MusicGen-Melody follows the clip's melody (chroma) and a caption for the genre; the strength ring sets how strongly it follows the caption.`;
    if (id === 'orchestra-gpt') return `${where} ${m.detail || 'Demucs + Basic Pitch hear the melody, the GPT writes the orchestra'}. It needs a clear singer or lead instrument, and only goes to Classical.`;
    return where;
  }

  /* Picking an examples model needs a demo clip it has examples for, and a genre it goes to. */
  async function selectMethod(id) {
    state.method = id;
    if (!targetsOf(id).includes(state.target)) state.target = targetsOf(id)[0];
    syncSelection();
    if (!isExamples(id) || !state.manifest) return;
    const ok = sourcesFor(id);
    if (state.clip && state.clip.demo && ok.includes(state.clip.demo)) return;
    if (!ok.length) return;
    const pick = ok.find((s) => s.id === state.lastDemo) || ok[0];
    if (state.clip) {
      toast(state.clip.demo
        ? `${method(id).short} has no example for this clip, so the ${genre(pick.genre).label.toLowerCase()} demo clip is loaded.`
        : `${method(id).short} only has the team's examples for the demo clips, so the ${genre(pick.genre).label.toLowerCase()} demo clip is loaded.`, 6000);
    }
    await loadDemo(pick.id);
  }

  function renderMethods() {
    $$('#methods .method').forEach((b) => {
      const on = b.dataset.method === state.method;
      b.setAttribute('aria-checked', String(on));
      b.tabIndex = on ? 0 : -1;
      const s = methodStatus(b.dataset.method);
      $('.method-tag', b).textContent = tagline(b.dataset.method);
      const el = $('[data-status]', b);
      el.className = 'status ' + s.cls;
      el.textContent = s.text;
      b.title = s.reason || '';
    });
    const examples = isExamples(state.method);
    const gpu = runsOnGpu(state.method);
    $('#optsVae').hidden = state.method !== 'vae';
    $('#vaeWhereField').hidden = !onGpu('vae');
    $('#vaeWhereGpu').textContent = `Your GPU (PyTorch, best.pt, ${vocoderOnGpu()})`;
    $$('.vae-browser-only').forEach((el) => { el.hidden = state.method === 'vae' && gpu; });
    $('#optsExamples').hidden = !examples;
    $('#optsGpu').hidden = !(gpu && state.method !== 'vae');
    if (gpu) $('#optsGpuText').textContent = gpuNote(state.method);
    // Uploads only make sense for a model that runs here.
    $('#dropzone').classList.toggle('is-off', examples);
    $('#fileInput').disabled = examples;
    $('#dropNote').hidden = !examples;
    wheel.setPresetsEnabled(!examples && hasStrength(state.method));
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
      if (!isExamples(state.method) || sourcesFor(state.method).includes(s)) state.lastDemo = s.id;
      await setClip({ kind: 'demo', name: `${genre(s.genre).label} excerpt`, file, url: s.audio, buffer, demo: s, genre: s.genre });
      if (isExamples(state.method) && !sourcesFor(state.method).includes(s)) {
        const others = sourcesFor(state.method).map((x) => genre(x.genre).label.toLowerCase()).join(', ');
        toast(`${method(state.method).short} has no example for this clip: try the ${others} clip, or the VAE.`, 6000);
      }
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function loadUpload(file) {
    if (!file) return;
    if (isExamples(state.method)) { toast(`${method(state.method).short} only has the team's examples. Choose the VAE to transform your own clip.`, 6000); return; }
    if (file.size > 60 * 1024 * 1024) { toast('That file is over 60 MB. Trim it to a short clip first.'); return; }
    try {
      setBusy('Decoding your clip', 0);
      const full = await decodeBlob(file);
      const cut = bufferSlice(full, CFG.limits.max_seconds);
      const blob = window.MSWav.toWav(cut);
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
    c.id = 'clip' + (++clipCounter);
    c.duration = c.buffer.duration;
    state.clip = c;
    state.takes = [];
    state.current = null;
    state.moved = null;
    state.ab = 'original';
    if (c.demo) {
      Object.entries(c.demo.outputs).forEach(([m, byTarget]) => {
        if (!method(m)) return;
        Object.entries(byTarget).forEach(([t, url]) => {
          state.takes.push({ key: `${m}|${t}|gallery`, clipId: c.id, method: m, target: t, preset: null, url, kind: 'gallery', ext: 'mp3' });
        });
      });
      Object.entries(state.manifest.references || {}).forEach(([t, url]) => {
        if (t !== c.genre && genre(t)) state.takes.push({ key: `reference|${t}`, clipId: c.id, method: 'reference', target: t, preset: null, url, kind: 'reference', ext: 'mp3' });
      });
      if (state.target === c.genre) {
        const can = targetsOf(state.method);
        state.target = (can.find((g) => g !== c.genre) || CFG.genres.find((g) => g.id !== c.genre).id);
        wheel.setGenre(state.target);
      }
    }
    $$('#demoChips .demo-chip').forEach((b) => b.setAttribute('aria-checked', String(!!c.demo && b.dataset.source === c.demo.id)));
    $('#clipCard').hidden = false;
    $('#clipName').textContent = c.name;
    $('#clipMeta').textContent = c.kind === 'demo'
      ? `${mmss(c.duration)} · GTZAN excerpt · the VAE live, plus the team's examples`
      : `${mmss(c.duration)}${c.fullSeconds > c.duration + 0.5 ? ` used of ${mmss(c.fullSeconds)}` : ''} · stays on this device`;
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
    if (runsOnGpu(m)) return 'gpu';
    return m === 'vae' ? $('#vaeStyle').value + ':' + $('#vaeQuality').value : '';
  }
  const presetFor = (m) => (hasStrength(m) ? state.preset : null);

  function findTake() {
    const live = state.takes.find((t) => t.kind === 'live' && t.key === takeKey(state.method, state.target, presetFor(state.method), variantFor(state.method)));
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
    if (!t && state.ab === 'styled') { state.ab = 'original'; listen(); }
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
    if (ab === 'styled' && !state.current) {
      toast(isExamples(state.method) ? `Turn the wheel to ${targetsOf(state.method).length < CFG.genres.length ? targetsOf(state.method).map((g) => genre(g).label).join(', ') : 'another genre'} to hear the team's example.` : 'No styled take for this choice yet: press Transform.');
      return;
    }
    state.ab = ab;
    listen();
    renderAB();
    applyTheme();
  }

  const shortOf = (t) => (t.kind === 'reference' ? 'Real clip' : method(t.method).short);

  function renderAB() {
    $$('.ab [data-ab]').forEach((b) => {
      b.setAttribute('aria-checked', String(b.dataset.ab === state.ab));
      if (b.dataset.ab === 'styled') b.disabled = !state.current;
    });
    const heard = state.ab === 'styled' && state.current;
    // Small label on top, big label below.
    wheel.setCenter(heard ? shortOf(state.current) : 'Hearing', heard ? genre(state.current.target).label : 'Original');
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
    if (t.kind === 'reference') return `Real ${genre(t.target).label} clip`;
    return `${genre(t.target).label} · ${method(t.method).short}${t.preset ? ' · ' + preset(t.preset).label : ''}`;
  }
  function takeMeta(t) {
    if (t.kind === 'reference') return 'a different piece, for comparison';
    if (t.kind === 'gallery') return t.method === 'vae' ? 'pre-rendered with our VAE' : t.method === 'orchestra-gpt' ? 'written by our GPT, played by FluidSynth' : 'example rendered by the team';
    return (t.where || 'live') + (t.seconds ? ` · ${t.seconds.toFixed(1)} s` : '');
  }

  function renderTakes() {
    const host = $('#takes');
    host.innerHTML = '';
    if (!state.clip) {
      host.innerHTML = '<li class="takes-empty">Pick a demo clip (or upload one for the VAE), a genre and a model. ACE-Step, MusicGen and the Orchestra GPT play the team\'s examples.</li>';
      return;
    }
    const order = { live: 0, gallery: 1, reference: 2 };
    const takes = state.takes.slice().sort((a, b) => order[a.kind] - order[b.kind]);
    const shown = takes.filter((t) => t.kind === 'live' || t.target === state.target);
    if (!shown.length) {
      host.innerHTML = `<li class="takes-empty">${state.target === state.clip.genre
        ? 'This clip is already ' + genre(state.target).label + ': turn the wheel to another genre.'
        : 'No takes toward ' + genre(state.target).label + ' yet. Press Transform.'}</li>`;
      return;
    }
    shown.forEach((t) => {
      const li = document.createElement('li');
      li.className = 'take' + (t === state.current ? ' is-current' : '');
      li.innerHTML = `<button type="button" class="take-play" aria-label="Listen to ${takeLabel(t)}">
          <span class="swatch s${SLOT[t.method]}" aria-hidden="true"></span>
          <span class="take-main"><span class="take-name">${takeLabel(t)}</span>
          <span class="take-meta">${takeMeta(t)}</span></span>
        </button>
        <a class="icon-btn take-dl" aria-label="Download ${takeLabel(t)}" title="Download"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4.5V15M7.5 10.5 12 15l4.5-4.5"/><path d="M4.5 16.5v1a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-1"/></svg></a>`;
      $('.take-play', li).addEventListener('click', () => {
        if (t.kind !== 'reference') state.method = t.method;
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
      a.download = t.kind === 'reference'
        ? `reference-${t.target}.${t.ext}`
        : `${slug(state.clip.name)}_mindscape-${t.method}-${t.target}${t.preset ? '-' + t.preset : ''}.${t.ext || 'wav'}`;
      li.appendChild(a);
      host.appendChild(li);
    });
  }

  /* ---------------- run (the VAE only) ---------------- */
  function runPlan() {
    const m = state.method;
    if (isExamples(m)) {
      if (!state.clip) return { label: 'Pick a demo clip', disabled: true, where: `${method(m).short}: the team's examples for the four demo clips.` };
      if (!targetsOf(m).includes(state.target) && state.target !== state.clip.genre) {
        return { label: `Turn the wheel to ${targetsOf(m).map((g) => genre(g).label).join(', ')}`, disabled: true, where: `${method(m).short} only writes toward ${targetsOf(m).map((g) => genre(g).label).join(', ')}.` };
      }
      if (m === 'orchestra-gpt') return { label: 'Turn the wheel to listen', disabled: true, where: 'Pre-rendered with the team\'s pipeline: Demucs + Basic Pitch hear the melody, the GPT writes the orchestra · strength does not apply' };
      return { label: 'Turn the wheel to listen', disabled: true, where: 'Pre-rendered by the team · one example per direction · strength does not apply' };
    }
    if (!state.clip) return { label: 'Choose a clip', disabled: true, where: 'Upload a clip or pick a demo clip to start.' };
    const s = methodStatus(m);
    const what = m === 'orchestra-gpt' ? 'Write the orchestra' : `Transform to ${genre(state.target).label}`;
    if (s.cls !== 'ok') return { label: what, disabled: true, where: s.reason };
    if (!targetsOf(m).includes(state.target)) {
      return { label: `Turn the wheel to ${targetsOf(m).map((g) => genre(g).label).join(', ')}`, disabled: true, where: `${method(m).short} only writes toward ${targetsOf(m).map((g) => genre(g).label).join(', ')}.` };
    }
    if (state.target === state.clip.genre) return { label: what, disabled: true, where: 'This clip is already this genre: turn the wheel to another one.' };
    if (runsOnGpu(m)) {
      return { label: what, where: `On your GPU (${local.gpu || 'this computer'}) through the Mindscape app · the clip goes to this computer only${noLora(m) ? ' · base model, no LoRA' : ''}` };
    }
    const note = window.MSVae.info ? 'Runs on this device · nothing is uploaded' : 'Runs on this device · first run downloads the model (32 MB) · nothing is uploaded';
    return { label: what, where: note };
  }

  function renderRun() {
    const plan = runPlan();
    const btn = $('#runBtn');
    $('#runLabel').textContent = state.busy ? state.busy : plan.label;
    btn.disabled = !!state.busy || !!plan.disabled;
    const mini = $('#runWhere').dataset.mini;
    $('#runWhere').textContent = (inBrowser(state.method) && !runsOnGpu(state.method) && mini) || plan.where || '';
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

  /* The VAE in this browser: ONNX in a Web Worker, Griffin-Lim in JavaScript. */
  async function runBrowser(c, target, p, stage) {
    stage('Loading the VAE', 0);
    if (!c.analysis) {
      if (!c.analysing || c.analysisError) { showMiniStatus(''); analyse(c); }
      await c.analysing;
    }
    const { example } = vaeTargetIndex();
    const out = await window.MSVae.render(c.id, {
      target, strength: Number(method('vae').params[p].style_mix), example, iterations: Number($('#vaeQuality').value),
    }, (s, f) => stage(s === 'Vocoder' ? 'Vocoder (Griffin-Lim)' : s, f));
    state.moved = out;
    return { blob: window.MSWav.toWav(monoBuffer(out.wav, out.sampleRate)), where: 'in your browser' };
  }

  /* Any model on this computer's GPU, through the Mindscape app (server/app.py). */
  async function runGpu(c, m, target, p, stage) {
    stage('Sending the clip to the app', 0);
    const out = await local.transform(c.file, c.file.name, { model: m, target, preset: hasStrength(m) ? p : 'balanced' }, stage);
    const heard = out.detail && out.detail.heard ? ` · heard ${out.detail.heard}` : '';
    return { blob: out.blob, where: `on your GPU${m === 'vae' ? ' · ' + vocoderOnGpu() : ''}${noLora(m) ? ' · base model, no LoRA' : ''}${heard}`, seconds: out.seconds };
  }

  async function run() {
    const plan = runPlan();
    if (plan.disabled || state.busy || !isLive(state.method)) return;
    const c = state.clip, m = state.method, target = state.target, p = presetFor(state.method);
    const variant = variantFor(m);
    const t0 = performance.now();
    const stage = (label, f) => setBusy(label, f);
    try {
      const out = runsOnGpu(m) ? await runGpu(c, m, target, p, stage) : await runBrowser(c, target, p, stage);
      if (state.clip !== c) return; // the clip changed while running
      const url = URL.createObjectURL(out.blob);
      const key = takeKey(m, target, p, variant);
      const old = state.takes.find((t) => t.key === key);
      if (old) { URL.revokeObjectURL(old.url); state.takes.splice(state.takes.indexOf(old), 1); }
      const take = { key, clipId: c.id, method: m, target, preset: p, variant, url, blob: out.blob, kind: 'live', where: out.where, ext: 'wav', seconds: out.seconds || (performance.now() - t0) / 1000 };
      state.takes.unshift(take);
      state.method = m; state.target = target; if (p) state.preset = p;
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

  /* ---------------- events ---------------- */
  let seeking = false;
  function bind() {
    window.addEventListener('hashchange', route);
    $('#fileInput').addEventListener('change', (e) => { loadUpload(e.target.files[0]); e.target.value = ''; });
    const dz = $('#dropzone');
    ['dragenter', 'dragover'].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); if (isLive(state.method)) dz.classList.add('is-drag'); }));
    ['dragleave', 'drop'].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove('is-drag'); }));
    dz.addEventListener('drop', (e) => { const f = e.dataTransfer.files && e.dataTransfer.files[0]; if (f) loadUpload(f); });
    $('#dropNoteVae').addEventListener('click', () => selectMethod('vae'));
    $('#clipClear').addEventListener('click', clearClip);
    $('#runBtn').addEventListener('click', run);
    $('#playBtn').addEventListener('click', async () => { if (state.owner !== 'studio') { await listen(); } player.toggle(); });
    $$('.ab [data-ab]').forEach((b) => b.addEventListener('click', () => setAB(b.dataset.ab)));
    const seek = $('#seek');
    seek.addEventListener('input', () => { seeking = true; player.seek((Number(seek.value) / 1000) * player.duration); });
    seek.addEventListener('change', () => { seeking = false; });
    $('#vaeStyle').addEventListener('change', syncSelection);
    $('#vaeWhere').addEventListener('change', syncSelection);
    $('#dropNoteApp').addEventListener('click', () => window.MSApp && window.MSApp.open());
    local.onChange(() => syncSelection());
    $('#vaeQuality').addEventListener('change', syncSelection);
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
    renderMethods();
    renderRun();
    renderAB();
    applyTheme();
    const [manifest, meta] = await Promise.allSettled([
      loadJson('demo/manifest.json' + QS), loadJson('models/vae/vae_meta.json' + QS),
    ]);
    state.manifest = manifest.status === 'fulfilled' ? manifest.value : null;
    state.vaeMeta = meta.status === 'fulfilled' ? meta.value : null;
    if (!state.manifest && location.protocol === 'file:') toast('Serve the site over http (python -m http.server in site/) to load the demo and the models.', 8000);
    buildDemoChips();
    renderMap();
    window.MSViews.init({
      manifest: state.manifest, cfg: CFG, player,
      owner: () => state.owner, onOwn: (o) => { state.owner = o; },
    });
    requestAnimationFrame(meter);
    local.start();
    window.MSDebug = { state, player, selectMethod };
  }

  init();
})();
