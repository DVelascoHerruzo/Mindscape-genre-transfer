/* The VAE transfer, as in model/vae/transfer.py (Bundle.transfer + vocoder.mel_to_audio with
   Griffin-Lim), split in two so the expensive half can be cached:

     analyse(wav)  → trim + level, log-mel, windows, ENCODER  (once per clip)
     render(...)   → move the style, DECODER, NNLS + Griffin-Lim  (per genre × strength)

   The ONNX sessions are injected (runEncoder / runDecoder), so this file runs unchanged in the
   browser worker (onnxruntime-web) and in the Node parity test. Depends on dsp.js. */
(function (root) {
  'use strict';

  const DSP = root.MindscapeDSP || (typeof require !== 'undefined' ? require('./dsp.js') : null);

  function prepare(meta) {
    return {
      meta,
      fb: DSP.prepareFilterbank(meta.filterbank),
      mean: Float32Array.from(meta.mean),
      std: Float32Array.from(meta.std),
      nm: meta.audio.n_mels,
      nbins: meta.audio.n_fft / 2 + 1,
      styleDim: meta.checkpoint.config.style_dim,
    };
  }

  /* Target style: one real training piece (example k) or, with example == null, the genre average. */
  function targetStyle(model, genre, example) {
    const g = model.meta.genres.indexOf(genre);
    if (g < 0) throw new Error('Unknown genre ' + genre);
    const v = example == null ? model.meta.centroids[g] : model.meta.examples[g][example % model.meta.examples[g].length];
    return Float32Array.from(v);
  }

  function softmax(row) {
    const mx = Math.max.apply(null, row);
    const e = row.map((v) => Math.exp(v - mx));
    const s = e.reduce((a, b) => a + b, 0);
    return e.map((v) => v / s);
  }

  /* wav: mono Float32Array at meta.audio.sample_rate, already cut to max_seconds. */
  async function analyse(model, wav, runEncoder) {
    const cfg = model.meta.audio;
    const leveled = DSP.trimAndLevel(wav, cfg.target_rms_db, cfg.silence_db);
    if (leveled.length < cfg.sample_rate * 0.5) throw new Error('The clip is too short (under half a second of sound).');
    const { mel, frames } = DSP.logMel(leveled, cfg, model.fb);
    const plan = DSP.windowPlan(frames, model.meta.windows.size, model.meta.windows.overlap);
    const batch = DSP.cutWindows(mel, model.nm, frames, plan, model.mean, model.std);
    const B = plan.starts.length;
    const enc = await runEncoder(batch, B);
    const G = model.meta.genres.length;
    const probs = new Array(G).fill(0);
    const styleMean = new Float32Array(model.styleDim);
    for (let b = 0; b < B; b++) {
      const p = softmax(Array.from(enc.logits.subarray(b * G, (b + 1) * G)));
      for (let g = 0; g < G; g++) probs[g] += p[g] / B;
      for (let d = 0; d < model.styleDim; d++) styleMean[d] += enc.style[b * model.styleDim + d] / B;
    }
    return { leveled, mel, frames, plan, B, content: enc.content, style: enc.style, probs, styleMean };
  }

  /* z_s' = (1 - strength) * z_s + strength * target, per window (transfer.move_style). */
  function moveStyles(model, styles, B, target, strength) {
    const D = model.styleDim;
    const out = new Float32Array(B * D);
    for (let b = 0; b < B; b++) for (let d = 0; d < D; d++) out[b * D + d] = (1 - strength) * styles[b * D + d] + strength * target[d];
    return out;
  }

  async function transferMel(model, state, target, strength, runDecoder) {
    const styles = moveStyles(model, state.style, state.B, target, strength);
    const out = await runDecoder(state.content, styles, state.B);
    return DSP.joinWindows(out, model.nm, state.frames, state.plan, model.mean, model.std);
  }

  async function render(model, state, target, strength, runDecoder, opts) {
    opts = opts || {};
    const stage = opts.onStage || (() => {});
    stage('Decoding', 0);
    const mel = await transferMel(model, state, target, strength, runDecoder);
    stage('Vocoder', 0);
    const voc = model.meta.vocoder;
    const linear = DSP.melToLinear(mel, model.nm, state.frames, model.fb, model.nbins, voc.nnls_iterations);
    const wav = DSP.griffinLim(linear, state.frames, model.meta.audio, {
      iterations: opts.iterations == null ? voc.iterations : opts.iterations,
      momentum: voc.momentum,
      seed: 0,
      onProgress: (f) => stage('Vocoder', f),
    });
    return { wav: DSP.safePeak(wav), mel };
  }

  /* 2-D point of a style vector in the exported PCA plane. */
  function project(model, v) {
    const p = model.meta.pca;
    let x = 0, y = 0;
    for (let d = 0; d < p.mean.length; d++) {
      const c = v[d] - p.mean[d];
      x += c * p.axes[0][d];
      y += c * p.axes[1][d];
    }
    return [x, y];
  }

  const api = { prepare, targetStyle, analyse, moveStyles, transferMel, render, project, softmax };
  root.MindscapeVAE = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof self !== 'undefined' ? self : globalThis);
