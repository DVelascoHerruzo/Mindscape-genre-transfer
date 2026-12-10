/* Runs ACE-Step and MusicGen on public Hugging Face Spaces, from the browser (docs/CONSTITUTION.md §4.3).

   No server of ours is involved: the page loads the official Gradio JS client (pinned in config.js "hf.client")
   and calls the Spaces' own APIs. Spaces and their settings are in config.js "hf.models".

   - ACE-Step: the ACE-Music/Ace-Step-v1.5 Space, Cover task, our caption and audio_cover_strength.
     It runs the base model: the team's LoRA only runs on a GPU server.
   - MusicGen: the facebook/MusicGen Space (musicgen-stereo-melody), our caption + the clip as the melody.
     That Space fixes the length (15 s) and the guidance, so the strength setting has no effect there.

   Both Spaces run on ZeroGPU, a shared GPU with a daily quota per visitor. An optional Hugging Face token
   (kept in localStorage, sent only to Hugging Face by the Gradio client) uses the visitor's own, larger quota.
*/
(function () {
  'use strict';

  const CFG = window.MS_CONFIG;
  const STORE = 'mindscape.hf';
  const listeners = new Set();
  let token = '';
  let runtime = {}; // model id -> { stage, checked } from the Hub API
  let clientModule = null;
  let checking = null;

  try { token = JSON.parse(localStorage.getItem(STORE) || '{}').token || ''; } catch (e) { /* private mode */ }

  const spec = (model) => CFG.hf.models[model];
  const isUrl = (space) => /^https?:\/\//.test(space); // a full URL = a local test app, not a Hub Space
  const spaceUrl = (model) => (isUrl(spec(model).space) ? spec(model).space : 'https://huggingface.co/spaces/' + spec(model).space);

  function emit() { listeners.forEach((fn) => fn({ token: !!token, runtime })); }

  function setToken(value) {
    token = (value || '').trim();
    try { localStorage.setItem(STORE, JSON.stringify({ token })); } catch (e) { /* private mode */ }
    emit();
  }

  function loadClient() {
    if (!clientModule) {
      clientModule = import(CFG.hf.client).catch((e) => {
        clientModule = null;
        throw new Error('Could not load the Hugging Face client (' + (e.message || e) + '). Check your connection.');
      });
    }
    return clientModule;
  }

  /* Is each Space running, asleep or broken? One small public Hub call per Space. */
  function check() {
    if (!checking) checking = checkNow().finally(() => { checking = null; });
    return checking;
  }
  async function checkNow() {
    await Promise.all(Object.keys(CFG.hf.models).map(async (model) => {
      const s = spec(model).space;
      if (isUrl(s)) { runtime[model] = { stage: 'RUNNING', checked: Date.now() }; return; }
      try {
        const r = await fetch('https://huggingface.co/api/spaces/' + s + '/runtime');
        runtime[model] = { stage: r.ok ? (await r.json()).stage || 'UNKNOWN' : 'UNKNOWN', checked: Date.now() };
      } catch (e) {
        runtime[model] = { stage: 'UNKNOWN', checked: Date.now() };
      }
    }));
    emit();
    return runtime;
  }

  function caption(target, prompt) {
    const text = (CFG.captions && CFG.captions[target]) || target;
    return prompt && prompt.trim() ? text + ', ' + prompt.trim().slice(0, 200) : text;
  }

  /* Turn Space/ZeroGPU errors into something a visitor can act on. */
  function friendly(msg, model) {
    const m = String(msg || '').replace(/<[^>]+>/g, '').trim();
    if (/quota/i.test(m)) {
      const wait = (m.match(/Try again in ([0-9:]+)/i) || [])[1];
      return (token ? 'Your Hugging Face GPU quota for today is used up' : 'The free anonymous Hugging Face GPU quota is used up')
        + (wait ? ' (resets in ' + wait + ')' : '') + '. '
        + (token ? 'Try again later, or switch "Run on" to a GPU server.' : 'Add a free Hugging Face token (the Models button at the top) for more, or use a GPU server.');
    }
    if (/ZeroGPU client error|Internal Gradio error/i.test(m)) {
      return token
        ? 'The ' + spec(model).space + ' Space refused the request (' + m + '). It may be busy: try again in a minute, or use a GPU server.'
        : 'The ' + spec(model).space + ' Space refused an anonymous request (' + m + '). It seems to accept only signed-in calls from other sites: add a free Hugging Face token with the Models button at the top.';
    }
    if (/\b(sleeping|paused|building)\b|space metadata|could not (resolve|get) (app config|space)/i.test(m)) return 'The ' + spec(model).space + ' Space is not running right now (' + m + ').';
    if (/401|403|invalid.*token|unauthori[sz]ed/i.test(m)) return 'Hugging Face rejected the token. Check it, or remove it to run anonymously.';
    return 'Hugging Face: ' + (m || 'the Space returned an error.');
  }

  /* ACE-Step's generation endpoint has ~50 inputs, several without labels. Find the ones we set by name, label
     or default value (not by position), so a Space update fails loudly instead of sending wrong values. */
  function aceInputs(endpoint, s, values) {
    const ps = endpoint.parameters;
    const byName = (n) => ps.find((p) => p.parameter_name === n);
    const byLabel = (l) => ps.find((p) => p.label === l);
    const py = (p) => (p && p.python_type && p.python_type.type) || '';
    const instruction = ps.find((p) => typeof p.parameter_default === 'string' && /^Fill the audio semantic mask/.test(p.parameter_default));
    const strength = instruction && ps[ps.indexOf(instruction) + 1];
    const task = strength && ps[ps.indexOf(strength) + 1];
    const need = {
      model: byName('selected_model'), mode: byName('generation_mode'), caption: byLabel('Prompt'), lyrics: byLabel('Lyrics'),
      steps: byLabel('DiT Inference Steps'), randomSeed: byLabel('Random Seed'), batch: byLabel('batch size'), source: byLabel('Source Audio'),
      format: byLabel('Audio Format'), thinking: byLabel('Thinking'), instruction,
      strength: py(strength) === 'float' ? strength : null,
      task: /'cover'/.test(py(task)) ? task : null,
    };
    const missing = Object.keys(need).filter((k) => !need[k]);
    if (missing.length) throw new Error('The ' + s.space + ' Space has changed its interface (' + missing.join(', ') + ' not found). Use a GPU server for ACE-Step.');

    const data = {};
    ps.forEach((p) => { data[p.parameter_name] = p.parameter_has_default ? p.parameter_default : null; });
    const set = (p, v) => { data[p.parameter_name] = v; };
    if (new RegExp("'" + s.dit + "'").test(py(need.model))) set(need.model, s.dit);
    // Other DiT models the Space offers, for one retry if the chosen one is not initialised there.
    Object.defineProperty(data, '_alternatives', { value: (py(need.model).match(/'([^']+)'/g) || []).map((x) => x.slice(1, -1)).filter((x) => x !== data[need.model.parameter_name]) });
    Object.defineProperty(data, '_modelParam', { value: need.model.parameter_name });
    set(need.mode, 'cover');
    set(need.caption, values.caption);
    set(need.lyrics, '');
    set(need.steps, s.steps || 8);
    set(need.randomSeed, true);
    set(need.batch, 1);
    set(need.source, values.file);
    set(need.format, 'mp3');
    set(need.thinking, false); // Cover uses the source's audio codes, not the LM planner
    set(need.instruction, s.instruction);
    set(need.strength, values.strength);
    set(need.task, 'cover');
    ['Get Scores', 'Get LRC'].forEach((l) => { const p = byLabel(l); if (p) set(p, false); });
    return data;
  }

  /* blob: the clip as WAV (decodes on any Space without ffmpeg). Resolves to { blob, ext, detail }. onProgress(stage, fraction). */
  async function transform(blob, filename, opts, onProgress) {
    const { model, target, preset, prompt } = opts;
    const s = spec(model);
    if (!s) throw new Error(model + ' does not run on Hugging Face.');
    onProgress('Loading the Hugging Face client', 0.01);
    const { Client, handle_file } = await loadClient();
    onProgress('Connecting to ' + s.space, 0.03);
    let client;
    try {
      client = await Client.connect(s.space, Object.assign({ events: ['data', 'status'] }, token ? { token } : {}));
    } catch (e) {
      throw new Error(friendly((e && e.message) || e, model));
    }
    const file = handle_file(new File([blob], filename || 'clip.wav', { type: blob.type || 'audio/wav' }));
    const cap = caption(target, prompt);
    let data, audioAt = 0, statusAt = -1;
    if (model === 'musicgen') {
      data = { texts: cap, melodies: file };
    } else {
      const api = await client.view_api();
      const endpoint = api.named_endpoints[s.endpoint];
      if (!endpoint) throw new Error('The ' + s.space + ' Space no longer offers ' + s.endpoint + '. Use a GPU server for ACE-Step.');
      const strength = Number(CFG.methods.find((m) => m.id === model).params[preset].audio_cover_strength);
      data = aceInputs(endpoint, s, { caption: cap, file, strength });
      audioAt = Math.max(0, endpoint.returns.findIndex((r) => /Generated Music \(Sample 1\)/.test(r.label)));
      statusAt = endpoint.returns.findIndex((r) => r.label === 'Generation Status');
    }

    // The Spaces report queue position but not progress, so the bar is an estimate from the expected time.
    const t0 = performance.now();
    let label = 'Waiting for a Hugging Face GPU';
    const tick = setInterval(() => {
      const f = 0.05 + 0.88 * (1 - Math.exp(-(performance.now() - t0) / 1000 / (s.expect_seconds || 60)));
      onProgress(label, f);
    }, 500);
    let result = null, lastStatus = '';
    const runOnce = async (payload) => {
      result = null;
      lastStatus = '';
      const job = client.submit(s.endpoint, payload);
      for await (const ev of job) {
        if (ev.type === 'status') {
          if (ev.stage === 'error') throw new Error(friendly(ev.message || ev.title, model));
          if (ev.stage === 'pending') label = ev.position > 0 ? 'Queued on Hugging Face (' + ev.position + ' ahead)' : 'Waiting for a Hugging Face GPU';
          if (ev.stage === 'generating') label = 'Generating on Hugging Face';
          if (ev.stage === 'complete') break;
        } else if (ev.type === 'data') {
          const out = ev.data && ev.data[audioAt];
          if (statusAt >= 0 && ev.data && typeof ev.data[statusAt] === 'string') lastStatus = ev.data[statusAt];
          if (out && (out.url || out.path)) result = out;
          if (model === 'musicgen' && result) break;
        }
      }
    };
    try {
      await runOnce(data);
      // ACE-Step: if the chosen DiT model is not loaded on this replica, try the Space's other model once.
      const alt = data._alternatives && data._alternatives[0];
      if (!result && alt && /not fully initiali[sz]ed|Missing components/i.test(lastStatus)) {
        label = 'Retrying with ' + alt;
        await runOnce(Object.assign({}, data, { [data._modelParam]: alt }));
      }
    } finally {
      clearInterval(tick);
    }
    if (!result) throw new Error(friendly(lastStatus.replace(/^[^\w]+/, '') || 'the Space returned no audio.', model));
    onProgress('Downloading the result', 0.96);
    const url = result.url || (client.config.root + '/gradio_api/file=' + result.path);
    const res = await fetch(url);
    if (!res.ok) throw new Error('Could not download the result from Hugging Face (' + res.status + ').');
    const out = await res.blob();
    const ext = (/\.(mp3|wav|flac|ogg)(\?|$)/i.exec(result.orig_name || result.path || url) || [, 'wav'])[1].toLowerCase();
    return { blob: out, ext, detail: s.space };
  }

  window.MSHf = {
    get hasToken() { return !!token; },
    get runtime() { return runtime; },
    spec, spaceUrl, caption, check, setToken, transform,
    onChange(fn) { listeners.add(fn); return () => listeners.delete(fn); },
  };
})();
