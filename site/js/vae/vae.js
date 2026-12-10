/* Main-thread client for the VAE worker. One request at a time (the worker is single-threaded).

     await MSVae.ready()                            → model info (genres, PCA plane, …)
     await MSVae.analyse(clipId, audioBuffer)       → { probs, point, seconds }
     await MSVae.render(clipId, opts, onProgress)   → { wav (Float32Array), sampleRate, point, moved, target }
*/
(function () {
  'use strict';

  // The ?v= this script was loaded with (stamped on deploy) is passed to the worker and its files.
  const QS = (document.currentScript && new URL(document.currentScript.src).search) || '';
  let worker = null, info = null, chain = Promise.resolve();
  let listener = null;

  function supported() {
    if (location.protocol === 'file:') return { ok: false, reason: 'Serve the site over http(s) to run the VAE (e.g. python -m http.server in site/).' };
    if (!window.Worker || !window.WebAssembly || !window.OfflineAudioContext) return { ok: false, reason: 'This browser cannot run the in-browser VAE.' };
    return { ok: true };
  }

  function getWorker() {
    if (!worker) {
      worker = new Worker('js/vae/vae-worker.js' + QS);
      worker.onmessage = (e) => { if (listener) listener(e.data); };
      worker.onerror = (e) => { if (listener) listener({ type: 'error', message: e.message || 'The VAE worker failed to start.' }); };
    }
    return worker;
  }

  /* Send one message and wait for the reply of the given type; progress goes to onProgress. */
  function request(msg, want, onProgress, transfer) {
    const run = () => new Promise((resolve, reject) => {
      listener = (m) => {
        if (m.type === 'progress') { if (onProgress) onProgress(m.stage, m.fraction); return; }
        listener = null;
        if (m.type === want) resolve(m);
        else reject(new Error(m.message || 'VAE worker error'));
      };
      getWorker().postMessage(msg, transfer || []);
    });
    const p = chain.then(run, run);
    chain = p.catch(() => {});
    return p;
  }

  async function ready(onProgress) {
    if (info) return info;
    const m = await request({ type: 'init' }, 'ready', onProgress);
    info = m.info;
    return info;
  }

  /* Mono, model sample rate, first max_seconds (the same cut as vae.audio.read_audio(seconds=30)). */
  async function toModelRate(buffer, rate, maxSeconds) {
    const seconds = Math.min(buffer.duration, maxSeconds);
    const ctx = new OfflineAudioContext(1, Math.max(1, Math.round(seconds * rate)), rate);
    const src = ctx.createBufferSource();
    // A mono destination down-mixes stereo as (L + R) / 2, like ffmpeg -ac 1.
    src.buffer = buffer;
    src.connect(ctx.destination);
    src.start();
    const out = await ctx.startRendering();
    return out.getChannelData(0).slice();
  }

  async function analyse(clipId, audioBuffer, onProgress) {
    const i = await ready(onProgress);
    const samples = await toModelRate(audioBuffer, i.sampleRate, i.maxSeconds);
    return request({ type: 'analyse', id: clipId, samples }, 'analysed', onProgress, [samples.buffer]);
  }

  function render(clipId, opts, onProgress) {
    return request({
      type: 'render', id: clipId, target: opts.target, strength: opts.strength,
      example: opts.example, iterations: opts.iterations,
    }, 'rendered', onProgress);
  }

  window.MSVae = { supported, ready, analyse, render, get info() { return info; } };
})();
