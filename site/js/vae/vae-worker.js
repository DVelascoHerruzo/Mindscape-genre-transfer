/* Web Worker: the Mindscape VAE in the browser (classic worker).
   ONNX Runtime Web (pinned) runs encoder.onnx / decoder.onnx; dsp.js + vae-core.js do the rest.

   in:  {type:'init'} · {type:'analyse', id, samples} · {type:'render', id, target, strength, example, iterations}
   out: {type:'progress', stage, fraction} · {type:'ready', info} · {type:'analysed', id, ...} ·
        {type:'rendered', id, wav, point, moved} · {type:'error', message} */
'use strict';

const ORT_VERSION = '1.31.1';
const ORT_BASE = 'https://cdn.jsdelivr.net/npm/onnxruntime-web@' + ORT_VERSION + '/dist/';
const QS = self.location.search; // ?v=<deploy>: new URLs on every deploy, so caches never mix versions
importScripts(ORT_BASE + 'ort.min.js', 'dsp.js' + QS, 'vae-core.js' + QS);

const MODEL_DIR = new URL('../../models/vae/', self.location.href).href;
const VAE = self.MindscapeVAE;
let model = null, enc = null, dec = null, ready = null;
const clips = new Map(); // id → analysed state (the latest two clips)

const post = (msg, transfer) => self.postMessage(msg, transfer || []);
const progress = (stage, fraction) => post({ type: 'progress', stage, fraction });

/* Large downloads can break mid-stream (mobile networks, flaky dev servers): retry twice. */
async function fetchWithProgress(url, label, share, offset) {
  for (let attempt = 1; ; attempt++) {
    try {
      return await fetchOnce(url, label, share, offset);
    } catch (err) {
      if (attempt >= 3 || /Could not download/.test(err.message)) throw err;
      progress(label + ' (retrying)', offset);
      await new Promise((r) => setTimeout(r, 600 * attempt));
    }
  }
}

/* Content-Length is only a progress hint: GitHub Pages gzips .onnx files, so it gives the
   compressed size while the stream yields the decompressed bytes. Size the result from the data. */
async function fetchOnce(url, label, share, offset) {
  const res = await fetch(url);
  if (!res.ok) throw new Error('Could not download ' + url.split('/').pop() + ' (' + res.status + ')');
  if (!res.body) return new Uint8Array(await res.arrayBuffer());
  const hint = Number(res.headers.get('content-length')) || 0;
  const reader = res.body.getReader();
  const chunks = [];
  let got = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    got += value.length;
    if (hint) progress(label, offset + share * Math.min(0.99, got / hint));
  }
  const out = new Uint8Array(got);
  let at = 0;
  for (const c of chunks) { out.set(c, at); at += c.length; }
  return out;
}

async function init() {
  ort.env.wasm.wasmPaths = ORT_BASE;
  ort.env.wasm.numThreads = self.crossOriginIsolated ? Math.min(4, self.navigator.hardwareConcurrency || 1) : 1;
  progress('Loading model', 0);
  const meta = await (await fetch(MODEL_DIR + 'vae_meta.json' + QS)).json();
  const encBytes = await fetchWithProgress(MODEL_DIR + 'encoder.onnx' + QS, 'Loading model', 0.48, 0);
  const decBytes = await fetchWithProgress(MODEL_DIR + 'decoder.onnx' + QS, 'Loading model', 0.48, 0.48);
  const opts = { executionProviders: ['wasm'], graphOptimizationLevel: 'all' };
  enc = await ort.InferenceSession.create(encBytes, opts);
  dec = await ort.InferenceSession.create(decBytes, opts);
  model = VAE.prepare(meta);
  progress('Loading model', 1);
  return {
    genres: meta.genres,
    params: meta.checkpoint.params,
    examples: meta.examples.map((g) => g.length),
    defaultExample: meta.default_example,
    pca: meta.pca,
    sampleRate: meta.audio.sample_rate,
    maxSeconds: meta.audio.max_seconds,
    iterations: meta.vocoder.iterations,
  };
}

async function runEncoder(batch, B) {
  const r = await enc.run({ mel: new ort.Tensor('float32', batch, [B, model.nm, model.meta.windows.size]) });
  return { content: r.content.data, style: r.style.data, logits: r.logits.data };
}

async function runDecoder(content, style, B) {
  const C = model.meta.checkpoint.config;
  const r = await dec.run({
    content: new ort.Tensor('float32', content, [B, C.content_dim, model.meta.windows.size / 4]),
    style: new ort.Tensor('float32', style, [B, C.style_dim]),
  });
  return r.mel.data;
}

self.onmessage = async (e) => {
  const m = e.data;
  try {
    if (!ready) ready = init();
    const info = await ready;
    if (m.type === 'init') {
      post({ type: 'ready', info });
    } else if (m.type === 'analyse') {
      progress('Encoding', 0);
      const state = await VAE.analyse(model, m.samples, runEncoder);
      clips.set(m.id, state);
      while (clips.size > 2) clips.delete(clips.keys().next().value);
      post({
        type: 'analysed', id: m.id, probs: state.probs, frames: state.frames, windows: state.B,
        seconds: state.leveled.length / model.meta.audio.sample_rate, point: VAE.project(model, state.styleMean),
      });
    } else if (m.type === 'render') {
      const state = clips.get(m.id);
      if (!state) throw new Error('Analyse the clip first.');
      const target = VAE.targetStyle(model, m.target, m.example);
      const t0 = performance.now();
      const out = await VAE.render(model, state, target, m.strength, runDecoder, {
        iterations: m.iterations, onStage: (stage, f) => progress(stage, f),
      });
      const moved = new Float32Array(state.styleMean.length);
      for (let d = 0; d < moved.length; d++) moved[d] = (1 - m.strength) * state.styleMean[d] + m.strength * target[d];
      post({
        type: 'rendered', id: m.id, wav: out.wav, sampleRate: model.meta.audio.sample_rate,
        seconds: (performance.now() - t0) / 1000,
        point: VAE.project(model, state.styleMean), moved: VAE.project(model, moved), target: VAE.project(model, target),
      }, [out.wav.buffer]);
    }
  } catch (err) {
    if (m.type === 'init') ready = null; // allow a retry after a network error
    post({ type: 'error', message: (err && err.message) || String(err) });
  }
};
