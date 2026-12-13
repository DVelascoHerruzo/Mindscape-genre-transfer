/* Node half of the VAE parity test (driven by scripts/parity/vae_parity.py).

     node vae_parity_node.js <work dir> <site dir>

   Reads input.f32 + job.json from <work dir>, runs site/js/vae (the exact browser code) with
   onnxruntime-web, writes js_mel.f32, js_tmel.f32, js_wav.f32 and js_timing.json.
   onnxruntime-web is resolved from ORT_WEB (a path) or the normal module search. */
'use strict';
const fs = require('fs');
const path = require('path');

const [work, site] = process.argv.slice(2);
const ort = require(process.env.ORT_WEB || 'onnxruntime-web');
const VAE = require(path.join(site, 'js/vae/vae-core.js'));

function readF32(file) {
  const b = fs.readFileSync(file);
  return new Float32Array(b.buffer, b.byteOffset, b.byteLength / 4).slice();
}
function writeF32(file, arr) {
  fs.writeFileSync(file, Buffer.from(arr.buffer, arr.byteOffset, arr.byteLength));
}

(async () => {
  const job = JSON.parse(fs.readFileSync(path.join(work, 'job.json'), 'utf8'));
  const meta = JSON.parse(fs.readFileSync(path.join(site, 'models/vae/vae_meta.json'), 'utf8'));
  ort.env.wasm.numThreads = 1;
  const enc = await ort.InferenceSession.create(path.join(site, 'models/vae/encoder.onnx'), { executionProviders: ['wasm'] });
  const dec = await ort.InferenceSession.create(path.join(site, 'models/vae/decoder.onnx'), { executionProviders: ['wasm'] });
  const model = VAE.prepare(meta);
  const C = meta.checkpoint.config;

  const runEncoder = async (batch, B) => {
    const r = await enc.run({ mel: new ort.Tensor('float32', batch, [B, meta.audio.n_mels, meta.windows.size]) });
    return { content: r.content.data, style: r.style.data, logits: r.logits.data };
  };
  const runDecoder = async (content, style, B) => {
    const r = await dec.run({
      content: new ort.Tensor('float32', content, [B, C.content_dim, meta.windows.size / 4]),
      style: new ort.Tensor('float32', style, [B, C.style_dim]),
    });
    return r.mel.data;
  };

  const wav = readF32(path.join(work, 'input.f32'));
  const t = {};
  let t0 = performance.now();
  const state = await VAE.analyse(model, wav, runEncoder);
  t.analyse = (performance.now() - t0) / 1000;
  writeF32(path.join(work, 'js_mel.f32'), state.mel);

  const target = VAE.targetStyle(model, job.genre, job.example);
  t0 = performance.now();
  const tmel = await VAE.transferMel(model, state, target, job.strength, runDecoder);
  t.decode = (performance.now() - t0) / 1000;
  writeF32(path.join(work, 'js_tmel.f32'), tmel);

  t0 = performance.now();
  const out = await VAE.render(model, state, target, job.strength, runDecoder);
  t.render_total = (performance.now() - t0) / 1000;
  writeF32(path.join(work, 'js_wav.f32'), out.wav);
  t.frames = state.frames;
  t.windows = state.B;
  t.probs = state.probs;
  fs.writeFileSync(path.join(work, 'js_timing.json'), JSON.stringify(t, null, 1));
  console.log(JSON.stringify(t));
})().catch((e) => { console.error(e); process.exit(1); });
