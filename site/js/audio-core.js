/* Shared Web Audio graph: sources → analyser → speakers. No effects, so every model output is heard
   exactly as rendered. The analyser drives the audio-reactive background and the wheel glow.
   The AudioContext is created on the first user gesture (play). */
(function () {
  'use strict';

  let ctx = null, input = null, analyser = null, samples = null, smooth = 0;

  function ensure() {
    if (ctx) return ctx;
    const AC = window.AudioContext || window.webkitAudioContext;
    ctx = new AC();
    input = ctx.createGain();
    analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    samples = new Float32Array(analyser.fftSize);
    input.connect(analyser);
    analyser.connect(ctx.destination);
    return ctx;
  }

  /* RMS level, smoothed, 0..1 (for visuals only). */
  function level() {
    if (!analyser) return 0;
    analyser.getFloatTimeDomainData(samples);
    let sq = 0;
    for (let i = 0; i < samples.length; i++) sq += samples[i] * samples[i];
    const rms = Math.sqrt(sq / samples.length);
    const v = Math.min(1, rms * 4.5);
    smooth += (v - smooth) * (v > smooth ? 0.35 : 0.08);
    return smooth;
  }

  window.MSAudio = {
    ensure,
    get ctx() { return ctx; },
    get input() { ensure(); return input; },
    level,
    async resume() { ensure(); if (ctx.state === 'suspended') await ctx.resume(); },
  };
})();
