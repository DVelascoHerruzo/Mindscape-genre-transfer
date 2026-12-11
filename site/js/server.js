/* Client for the optional Mindscape model server (server/app.py, docs/CONSTITUTION.md §4.2).

   The URL and key are kept in localStorage. A deep link can set them:
     index.html?server=https://xyz.trycloudflare.com#key=SECRET
   The key is read from the fragment (never sent to GitHub Pages) and removed from the address bar.
   Opening such a link also switches ACE-Step and MusicGen to this server (app.js reads `linked`), e.g.
     index.html?server=http://localhost:8000   to use this computer's GPU (server/start_local.ps1 opens it).
*/
(function () {
  'use strict';

  const STORE = 'mindscape.server';
  let url = '', key = '', health = null, status = 'off'; // off | checking | online | error
  let linked = false; // set by a ?server= link
  const listeners = new Set();

  function emit() { listeners.forEach((fn) => fn({ url, key, health, status })); }

  function normalise(u) {
    u = (u || '').trim().replace(/\/+$/, '');
    if (u && !/^https?:\/\//i.test(u)) u = (/^(localhost|127\.)/.test(u) ? 'http://' : 'https://') + u;
    return u;
  }

  function save() {
    try { localStorage.setItem(STORE, JSON.stringify({ url, key })); } catch (e) { /* private mode */ }
  }

  function restore() {
    try {
      const s = JSON.parse(localStorage.getItem(STORE) || '{}');
      url = s.url || '';
      key = s.key || '';
    } catch (e) { /* ignore */ }
    const params = new URLSearchParams(location.search);
    const hash = new URLSearchParams(location.hash.replace(/^#/, '').split('&').filter((p) => p.startsWith('key=')).join('&'));
    if (params.get('server')) { url = normalise(params.get('server')); linked = true; }
    if (hash.get('key')) key = hash.get('key');
    if (params.get('server') || hash.get('key')) {
      params.delete('server');
      const clean = location.pathname + (params.toString() ? '?' + params : '') + (location.hash.includes('key=') ? '' : location.hash);
      history.replaceState(null, '', clean);
      save();
    }
  }

  function headers() { return key ? { 'X-Mindscape-Key': key } : {}; }

  async function call(path, init) {
    if (!url) throw new Error('No model server connected.');
    let res;
    try {
      res = await fetch(url + path, Object.assign({ mode: 'cors' }, init || {}, { headers: Object.assign(headers(), (init && init.headers) || {}) }));
    } catch (e) {
      throw new Error('Cannot reach the server at ' + url + '. Is it running, and is the URL right?');
    }
    if (!res.ok) {
      let detail = res.statusText;
      try { detail = (await res.json()).detail || detail; } catch (e) { /* not JSON */ }
      throw new Error(res.status === 401 ? 'The server needs the right access key.' : detail);
    }
    return res;
  }

  async function check() {
    if (!url) { status = 'off'; health = null; emit(); return null; }
    if (status !== 'online') { status = 'checking'; emit(); } // background re-checks stay quiet
    try {
      const res = await call('/health');
      health = await res.json();
      status = 'online';
    } catch (e) {
      health = { error: e.message };
      status = 'error';
    }
    emit();
    return health;
  }

  async function connect(newUrl, newKey) {
    url = normalise(newUrl);
    key = (newKey || '').trim();
    save();
    return check();
  }

  function disconnect() {
    url = '';
    key = '';
    health = null;
    status = 'off';
    save();
    emit();
  }

  function modelReady(id) {
    return status === 'online' && health && health.models && health.models[id] && health.models[id].ready;
  }

  /* Submit, poll until done, then download the WAV. onProgress(stage, fraction, info). */
  async function transform(blob, filename, params, onProgress) {
    const form = new FormData();
    form.append('file', blob, filename || 'clip');
    Object.entries(params).forEach(([k, v]) => { if (v != null && v !== '') form.append(k, v); });
    const { id } = await (await call('/jobs', { method: 'POST', body: form })).json();
    let delay = 700;
    for (;;) {
      await new Promise((r) => setTimeout(r, delay));
      delay = Math.min(2500, delay * 1.25);
      const job = await (await call('/jobs/' + id)).json();
      if (job.status === 'error') throw new Error(job.error || 'The server could not transform the clip.');
      if (job.status === 'queued') onProgress('Queued' + (job.position > 1 ? ' (' + job.position + ' in line)' : ''), 0, job);
      else onProgress(job.stage || 'Running', job.progress || 0, job);
      if (job.status === 'done') {
        const audio = await (await call('/jobs/' + id + '/audio')).blob();
        return { blob: audio, seconds: job.seconds, params: job.params, detail: job.detail || null };
      }
    }
  }

  restore();

  window.MSServer = {
    get url() { return url; },
    get key() { return key; },
    get health() { return health; },
    get status() { return status; },
    get linked() { return linked; },
    get host() { try { return new URL(url).host; } catch (e) { return url; } },
    check, connect, disconnect, modelReady, transform,
    onChange(fn) { listeners.add(fn); return () => listeners.delete(fn); },
  };
})();
