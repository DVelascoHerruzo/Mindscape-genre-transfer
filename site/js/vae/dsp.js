/* Signal processing for the in-browser VAE: a line-by-line port of model/vae/audio.py and the
   Griffin-Lim used by model/vae (torchaudio.functional.griffinlim). Plain JavaScript with typed
   arrays, no dependencies. Runs in the Web Worker (importScripts) and in Node (require) so the
   parity tests exercise exactly this code.

   Layouts: a mel spectrogram is a Float32Array of n_mels * frames, row-major like torch's
   (128, frames). Linear spectra are frame-major: frames * bins. */
(function (root) {
  'use strict';

  /* ---------- FFT (iterative radix-2, complex, in place) ---------- */
  function makeFFT(n) {
    const levels = Math.round(Math.log2(n));
    if (1 << levels !== n) throw new Error('FFT size must be a power of two');
    const rev = new Uint32Array(n);
    for (let i = 0; i < n; i++) {
      let r = 0;
      for (let b = 0, x = i; b < levels; b++, x >>= 1) r = (r << 1) | (x & 1);
      rev[i] = r;
    }
    const cos = new Float64Array(n / 2);
    const sin = new Float64Array(n / 2);
    for (let i = 0; i < n / 2; i++) {
      cos[i] = Math.cos((2 * Math.PI * i) / n);
      sin[i] = Math.sin((2 * Math.PI * i) / n);
    }
    /* Forward uses e^{-2πi jk/n}; inverse uses e^{+2πi jk/n} and is NOT scaled (callers divide by n). */
    function transform(re, im, inverse) {
      for (let i = 0; i < n; i++) {
        const j = rev[i];
        if (j > i) {
          let t = re[i]; re[i] = re[j]; re[j] = t;
          t = im[i]; im[i] = im[j]; im[j] = t;
        }
      }
      const sgn = inverse ? -1 : 1;
      for (let size = 2; size <= n; size <<= 1) {
        const half = size >> 1;
        const step = n / size;
        for (let i = 0; i < n; i += size) {
          for (let j = 0, k = 0; j < half; j++, k += step) {
            const a = i + j;
            const b = a + half;
            const c = cos[k];
            const s = sgn * sin[k];
            const tre = re[b] * c + im[b] * s;
            const tim = im[b] * c - re[b] * s;
            re[b] = re[a] - tre;
            im[b] = im[a] - tim;
            re[a] += tre;
            im[a] += tim;
          }
        }
      }
    }
    return { n, transform };
  }

  /* torch.hann_window(n) (periodic). */
  function hann(n) {
    const w = new Float64Array(n);
    for (let i = 0; i < n; i++) w[i] = 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / n);
    return w;
  }

  /* torch 'reflect' padding: mirror without repeating the edge sample. */
  function reflectPad(x, pad) {
    const L = x.length;
    if (L <= pad) throw new Error('clip too short');
    const out = new Float64Array(L + 2 * pad);
    for (let j = 0; j < pad; j++) out[j] = x[pad - j];
    for (let j = 0; j < L; j++) out[pad + j] = x[j];
    for (let j = 0; j < pad; j++) out[pad + L + j] = x[L - 2 - j];
    return out;
  }

  /* STFT of a (pre-padded) signal, center=False, two real frames per complex FFT.
     onFrame(f, re, im) receives bins 0..n/2 (Float64Array views reused between calls). */
  function stftFrames(x, nfft, hop, window, fft, onFrame) {
    const frames = 1 + Math.floor((x.length - nfft) / hop);
    const half = nfft / 2;
    const re = new Float64Array(nfft);
    const im = new Float64Array(nfft);
    const aRe = new Float64Array(half + 1), aIm = new Float64Array(half + 1);
    const bRe = new Float64Array(half + 1), bIm = new Float64Array(half + 1);
    for (let f = 0; f < frames; f += 2) {
      const two = f + 1 < frames;
      const o1 = f * hop, o2 = (f + 1) * hop;
      for (let i = 0; i < nfft; i++) {
        re[i] = x[o1 + i] * window[i];
        im[i] = two ? x[o2 + i] * window[i] : 0;
      }
      fft.transform(re, im, false);
      for (let k = 0; k <= half; k++) {
        const zr = re[k], zi = im[k];
        const m = (nfft - k) % nfft;
        const wr = re[m], wi = im[m];
        aRe[k] = 0.5 * (zr + wr);
        aIm[k] = 0.5 * (zi - wi);
        bRe[k] = 0.5 * (zi + wi);
        bIm[k] = 0.5 * (wr - zr);
      }
      onFrame(f, aRe, aIm);
      if (two) onFrame(f + 1, bRe, bIm);
    }
    return frames;
  }

  /* ---------- audio.py ---------- */

  /* audio.trim_and_level: drop leading/trailing silence (−50 dB re. peak), then −23 dB RMS, peak ≤ 0.99. */
  function trimAndLevel(wav, targetDb, silenceDb) {
    targetDb = targetDb == null ? -23 : targetDb;
    silenceDb = silenceDb == null ? -50 : silenceDb;
    let peak = 0;
    for (let i = 0; i < wav.length; i++) peak = Math.max(peak, Math.abs(wav[i]));
    if (peak < 1e-5) throw new Error('The clip is silent.');
    const thr = peak * Math.pow(10, silenceDb / 20);
    let first = 0, last = wav.length;
    while (first < wav.length && !(Math.abs(wav[first]) > thr)) first++;
    while (last > first && !(Math.abs(wav[last - 1]) > thr)) last--;
    const out = new Float32Array(wav.subarray(first, last));
    let sq = 0;
    for (let i = 0; i < out.length; i++) sq += out[i] * out[i];
    const gain = Math.pow(10, targetDb / 20) / Math.sqrt(sq / out.length);
    let p = 0;
    for (let i = 0; i < out.length; i++) { out[i] *= gain; p = Math.max(p, Math.abs(out[i])); }
    const limit = Math.min(1, 0.99 / p);
    if (limit < 1) for (let i = 0; i < out.length; i++) out[i] *= limit;
    return out;
  }

  /* filterbank rows from vae_meta.json: [{start, w:[…]}] (n_mels rows over nfft/2+1 bins). */
  function prepareFilterbank(rows) {
    return rows.map((r) => ({ start: r.start, w: Float64Array.from(r.w) }));
  }

  /* audio.log_mel: (samples) → Float32Array(n_mels * frames), plus frames. */
  function logMel(wav, cfg, fb) {
    const nfft = cfg.n_fft, hop = cfg.hop;
    const x = reflectPad(wav, (nfft - hop) / 2);
    const fft = makeFFT(nfft);
    const window = hann(cfg.win);
    const frames = 1 + Math.floor((x.length - nfft) / hop);
    const nm = fb.length;
    const mel = new Float32Array(nm * frames);
    const mag = new Float64Array(nfft / 2 + 1);
    stftFrames(x, nfft, hop, window, fft, (f, re, im) => {
      for (let k = 0; k < mag.length; k++) mag[k] = Math.sqrt(re[k] * re[k] + im[k] * im[k] + 1e-9);
      for (let m = 0; m < nm; m++) {
        const row = fb[m];
        let s = 0;
        for (let j = 0; j < row.w.length; j++) s += row.w[j] * mag[row.start + j];
        mel[m * frames + f] = Math.log(Math.max(s, 1e-5));
      }
    });
    return { mel, frames };
  }

  /* ---------- transfer.py: in_windows ---------- */

  function windowPlan(frames, size, overlap) {
    const length = Math.max(frames, size);
    const starts = [];
    for (let s = 0; s < length - size; s += size - overlap) starts.push(s);
    starts.push(length - size);
    const ramp = new Float32Array(size).fill(1);
    for (let i = 0; i < overlap; i++) {
      const v = overlap === 1 ? 1 : 1 / overlap + (i * (1 - 1 / overlap)) / (overlap - 1); // torch.linspace(1/overlap, 1, overlap)
      ramp[i] = v;
      ramp[size - 1 - i] = v;
    }
    return { length, starts, ramp, size };
  }

  /* Cut (n_mels, frames) into a batch (B, n_mels, size), replicate-padding short clips; normalise. */
  function cutWindows(mel, nm, frames, plan, mean, std) {
    const { starts, size } = plan;
    const batch = new Float32Array(starts.length * nm * size);
    starts.forEach((s, b) => {
      for (let m = 0; m < nm; m++) {
        const src = m * frames;
        const dst = (b * nm + m) * size;
        for (let t = 0; t < size; t++) {
          const v = mel[src + Math.min(s + t, frames - 1)];
          batch[dst + t] = (v - mean[m]) / std[m];
        }
      }
    });
    return batch;
  }

  /* Cross-fade the decoded (normalised) windows back into (n_mels, frames), de-normalising. */
  function joinWindows(out, nm, frames, plan, mean, std) {
    const { starts, size, ramp, length } = plan;
    const acc = new Float64Array(nm * length);
    const weight = new Float64Array(length);
    starts.forEach((s, b) => {
      for (let t = 0; t < size; t++) weight[s + t] += ramp[t];
      for (let m = 0; m < nm; m++) {
        const src = (b * nm + m) * size;
        const dst = m * length + s;
        for (let t = 0; t < size; t++) acc[dst + t] += (out[src + t] * std[m] + mean[m]) * ramp[t];
      }
    });
    const mel = new Float32Array(nm * frames);
    for (let m = 0; m < nm; m++) for (let t = 0; t < frames; t++) mel[m * frames + t] = acc[m * length + t] / weight[t];
    return mel;
  }

  /* ---------- audio.mel_to_audio: NNLS (mel → linear) + Griffin-Lim ---------- */

  function melToLinear(mel, nm, frames, fb, nbins, iterations) {
    const linear = new Float32Array(frames * nbins);
    const top = new Float64Array(nbins);
    const cur = new Float64Array(nbins);
    const den = new Float64Array(nbins);
    const y = new Float64Array(nm);
    for (let t = 0; t < frames; t++) {
      top.fill(0);
      for (let m = 0; m < nm; m++) {
        const v = Math.exp(mel[m * frames + t]);
        const row = fb[m];
        for (let j = 0; j < row.w.length; j++) top[row.start + j] += row.w[j] * v;
      }
      cur.set(top);
      for (let it = 0; it < iterations; it++) {
        for (let m = 0; m < nm; m++) {
          const row = fb[m];
          let s = 0;
          for (let j = 0; j < row.w.length; j++) s += row.w[j] * cur[row.start + j];
          y[m] = s;
        }
        den.fill(0);
        for (let m = 0; m < nm; m++) {
          const row = fb[m];
          for (let j = 0; j < row.w.length; j++) den[row.start + j] += row.w[j] * y[m];
        }
        for (let k = 0; k < nbins; k++) cur[k] = (cur[k] * top[k]) / (den[k] + 1e-9);
      }
      linear.set(cur, t * nbins);
    }
    return linear;
  }

  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a = (a + 0x6d2b79f5) >>> 0;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  /* torch.istft(center=True, length=None) of (mag * phase), two frames per complex IFFT.
     Returns the signal of length hop * (frames - 1). */
  function istft(mag, phRe, phIm, frames, nfft, hop, window, fft, scratch) {
    const half = nfft / 2;
    const nb = half + 1;
    const total = nfft + hop * (frames - 1);
    const y = scratch.y;
    y.fill(0, 0, total);
    const re = scratch.re, im = scratch.im;
    for (let f = 0; f < frames; f += 2) {
      const two = f + 1 < frames;
      const oa = f * nb, ob = (f + 1) * nb;
      for (let k = 0; k <= half; k++) {
        const ma = mag[oa + k];
        let ar = ma * phRe[oa + k], ai = ma * phIm[oa + k];
        let br = 0, bi = 0;
        if (two) { const mb = mag[ob + k]; br = mb * phRe[ob + k]; bi = mb * phIm[ob + k]; }
        if (k === 0 || k === half) { ai = 0; bi = 0; } // irfft ignores these imaginary parts
        re[k] = ar - bi; im[k] = ai + br;
        if (k > 0 && k < half) { re[nfft - k] = ar + bi; im[nfft - k] = br - ai; }
      }
      fft.transform(re, im, true);
      const o1 = f * hop, o2 = (f + 1) * hop;
      for (let i = 0; i < nfft; i++) {
        y[o1 + i] += (re[i] / nfft) * window[i];
        if (two) y[o2 + i] += (im[i] / nfft) * window[i];
      }
    }
    const env = scratch.env; // precomputed overlap-added window^2
    const out = scratch.out;
    const L = hop * (frames - 1);
    for (let i = 0; i < L; i++) out[i] = y[half + i] / env[half + i];
    return out;
  }

  /* torchaudio.functional.griffinlim(power=1, rand_init=True) with the same update order.
     onProgress(fraction) is called every few iterations. */
  function griffinLim(mag, frames, cfg, opts) {
    opts = opts || {};
    const nfft = cfg.n_fft, hop = cfg.hop;
    const iterations = opts.iterations == null ? 64 : opts.iterations;
    const momentum = (opts.momentum == null ? 0.99 : opts.momentum) / (1 + (opts.momentum == null ? 0.99 : opts.momentum));
    const half = nfft / 2, nb = half + 1;
    const fft = makeFFT(nfft);
    const window = hann(cfg.win);
    const size = frames * nb;
    const rand = mulberry32(opts.seed == null ? 0 : opts.seed);
    const phRe = new Float32Array(size), phIm = new Float32Array(size);
    for (let i = 0; i < size; i++) { phRe[i] = rand(); phIm[i] = rand(); } // torch.rand(complex): both parts U[0,1)
    const prevRe = new Float32Array(size), prevIm = new Float32Array(size);
    const total = nfft + hop * (frames - 1);
    const env = new Float64Array(total);
    for (let f = 0; f < frames; f++) for (let i = 0; i < nfft; i++) env[f * hop + i] += window[i] * window[i];
    const L = hop * (frames - 1);
    const scratch = {
      y: new Float64Array(total), env, out: new Float64Array(L),
      re: new Float64Array(nfft), im: new Float64Array(nfft),
    };
    let first = true;
    for (let it = 0; it < iterations; it++) {
      const signal = istft(mag, phRe, phIm, frames, nfft, hop, window, fft, scratch);
      const padded = reflectPad(signal, half); // stft(center=True, pad_mode='reflect')
      stftFrames(padded, nfft, hop, window, fft, (f, re, im) => {
        const o = f * nb;
        for (let k = 0; k < nb; k++) {
          const rr = re[k], ri = im[k];
          let ar = rr, ai = ri;
          if (!first) { ar -= momentum * prevRe[o + k]; ai -= momentum * prevIm[o + k]; }
          const norm = Math.sqrt(ar * ar + ai * ai) + 1e-16;
          phRe[o + k] = ar / norm; phIm[o + k] = ai / norm;
          prevRe[o + k] = rr; prevIm[o + k] = ri;
        }
      });
      first = false; // tprev starts at 0, so the first update has no momentum term
      if (opts.onProgress && (it % 4 === 3 || it === iterations - 1)) opts.onProgress((it + 1) / iterations);
    }
    const signal = istft(mag, phRe, phIm, frames, nfft, hop, window, fft, scratch);
    const wav = new Float32Array(frames * hop); // audio.mel_to_audio pads to frames * hop
    for (let i = 0; i < L; i++) wav[i] = signal[i];
    return wav;
  }

  /* audio.write_wav's level rule: scale down only if the peak exceeds 0.99. */
  function safePeak(wav) {
    let p = 0;
    for (let i = 0; i < wav.length; i++) p = Math.max(p, Math.abs(wav[i]));
    const g = 1 / Math.max(1, p / 0.99);
    if (g < 1) for (let i = 0; i < wav.length; i++) wav[i] *= g;
    return wav;
  }

  /* 16-bit PCM WAV bytes. */
  function wavBytes(channels, sampleRate) {
    const n = channels[0].length, nc = channels.length;
    const buf = new ArrayBuffer(44 + n * nc * 2);
    const v = new DataView(buf);
    const str = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
    str(0, 'RIFF'); v.setUint32(4, 36 + n * nc * 2, true); str(8, 'WAVE');
    str(12, 'fmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, nc, true);
    v.setUint32(24, sampleRate, true); v.setUint32(28, sampleRate * nc * 2, true);
    v.setUint16(32, nc * 2, true); v.setUint16(34, 16, true);
    str(36, 'data'); v.setUint32(40, n * nc * 2, true);
    let o = 44;
    for (let i = 0; i < n; i++) {
      for (let c = 0; c < nc; c++) {
        const s = Math.max(-1, Math.min(1, channels[c][i]));
        v.setInt16(o, s < 0 ? s * 0x8000 : s * 0x7fff, true);
        o += 2;
      }
    }
    return buf;
  }

  const api = {
    makeFFT, hann, reflectPad, stftFrames, trimAndLevel, prepareFilterbank, logMel,
    windowPlan, cutWindows, joinWindows, melToLinear, griffinLim, safePeak, wavBytes, mulberry32,
  };
  root.MindscapeDSP = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof self !== 'undefined' ? self : globalThis);
