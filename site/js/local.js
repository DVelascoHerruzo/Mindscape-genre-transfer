/* The Mindscape app on this computer: the model server (server/app.py) started by "Mindscape - Start.bat",
   which runs the real models on the visitor's own GPU and also serves this site at http://localhost:8000/.

   - Opened from the app (localhost:8000), the site finds it at its own address, with no prompt.
   - Opened from GitHub Pages, the site only looks for it after the visitor presses "Connect" in the app dialog
     (Chrome then asks once to let the page reach this device). That choice is remembered, so later visits
     connect on their own.
   A clip sent to the app goes to this computer only: the server listens on 127.0.0.1. */
(function () {
  'use strict';

  const PORT = 8000;
  const STORE = 'mindscape.app';
  const sameOrigin = /^(localhost|127\.0\.0\.1)$/.test(location.hostname) && String(location.port) === String(PORT);
  let base = sameOrigin ? '' : 'http://localhost:' + PORT;
  let health = null;
  let status = 'off'; // off | checking | online | error
  let timer = null;
  const listeners = new Set();

  const emit = () => listeners.forEach((fn) => fn({ status, health }));
  const remembered = () => { try { return localStorage.getItem(STORE) === 'on'; } catch (e) { return false; } };
  const remember = (on) => { try { if (on) localStorage.setItem(STORE, 'on'); else localStorage.removeItem(STORE); } catch (e) { /* private mode */ } };

  async function call(path, init) {
    let res;
    try {
      res = await fetch(base + path, Object.assign({ mode: 'cors', cache: 'no-store' }, init || {}));
    } catch (e) {
      throw new Error('The Mindscape app is not running on this computer.');
    }
    if (!res.ok) {
      let detail = res.statusText;
      try { detail = (await res.json()).detail || detail; } catch (e) { /* not JSON */ }
      throw new Error(detail);
    }
    return res;
  }

  function schedule() {
    clearTimeout(timer);
    if (status === 'off') return;
    // While models load, look often; once everything is up, only check that the app is still running.
    const loading = health && health.models && Object.values(health.models).some((m) => !m.ready && /loading/i.test(m.reason || ''));
    timer = setTimeout(check, loading ? 3000 : 20000);
  }

  async function check() {
    if (status !== 'online') { status = 'checking'; emit(); }
    try {
      const h = await (await call('/health')).json();
      if (h.app !== 'mindscape' && !h.models) throw new Error('Something else is running on port ' + PORT + '.');
      health = h;
      status = 'online';
    } catch (e) {
      health = { error: e.message };
      status = sameOrigin || remembered() ? 'error' : 'off';
    }
    emit();
    schedule();
    return status === 'online';
  }

  async function connect() {
    remember(true);
    status = 'checking';
    emit();
    const ok = await check();
    if (!ok && !sameOrigin) { status = 'error'; emit(); }
    return ok;
  }

  function disconnect() {
    remember(false);
    clearTimeout(timer);
    health = null;
    status = 'off';
    emit();
  }

  const ready = (id) => status === 'online' && !!(health && health.models && health.models[id] && health.models[id].ready);
  const model = (id) => (health && health.models && health.models[id]) || null;

  /* Upload the clip, wait for the GPU, download the WAV. onProgress(stage, fraction). */
  async function transform(blob, filename, params, onProgress) {
    const form = new FormData();
    form.append('file', blob, filename || 'clip.wav');
    Object.entries(params).forEach(([k, v]) => { if (v != null && v !== '') form.append(k, v); });
    const { id } = await (await call('/jobs', { method: 'POST', body: form })).json();
    let delay = 600;
    for (;;) {
      await new Promise((r) => setTimeout(r, delay));
      delay = Math.min(2000, delay * 1.25);
      const job = await (await call('/jobs/' + id)).json();
      if (job.status === 'error') throw new Error(job.error || 'The app could not transform the clip.');
      if (job.status === 'queued') onProgress('Waiting for the GPU' + (job.position > 1 ? ` (${job.position} in line)` : ''), 0);
      else onProgress(job.stage || 'Running', job.progress || 0);
      if (job.status === 'done') {
        const audio = await (await call('/jobs/' + id + '/audio')).blob();
        return { blob: audio, seconds: job.seconds, detail: job.detail || null };
      }
    }
  }

  window.MSLocal = {
    get status() { return status; },
    get health() { return health; },
    get sameOrigin() { return sameOrigin; },
    get gpu() { return health && health.gpu && health.gpu.name ? health.gpu.name : null; },
    check, connect, disconnect, ready, model, transform,
    start() { if (sameOrigin || remembered()) check(); },
    onChange(fn) { listeners.add(fn); return () => listeners.delete(fn); },
  };
})();
