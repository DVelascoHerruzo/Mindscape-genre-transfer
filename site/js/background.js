/* Mindscape background: a calm, slowly drifting light field that breathes with the audio.
   Drawn at reduced resolution on a canvas and softened with a CSS blur.
   MSBackground.setPalette(name) · MSBackground.setLevel(0..1). Palettes follow the genre
   themes in docs/engineering/CONSTITUTION.md §2 (green = original). */
(function () {
  'use strict';

  const canvas = document.getElementById('bg');
  if (!canvas) return;
  const ctx = canvas.getContext('2d', { alpha: false });
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const RENDER_SCALE = 0.4;
  const FRAME_MS = 1000 / 30;

  const PALETTES = {
    green: { base: ['#040a07', '#020504', '#010201'], lights: ['#1fbf7a', '#0e7a4d', '#2ee59d', '#0a4d33'], gain: 0.85 },
    mono: { base: ['#0b0b0c', '#060607', '#020202'], lights: ['#d9d9de', '#8a8a92', '#f2f2f2', '#4a4a50'], gain: 0.5 },
    jazz: { base: ['#0d0a04', '#060402', '#020100'], lights: ['#e6a930', '#8f6410', '#ffc247', '#5a3e08'], gain: 0.75 },
    metal: { base: ['#0e0405', '#070202', '#020000'], lights: ['#e0303a', '#8a1018', '#ff3b3b', '#520a0e'], gain: 0.8 },
    pop: { base: ['#0e040a', '#070205', '#020001'], lights: ['#e8509c', '#8f1f5c', '#ff5fae', '#56123a'], gain: 0.8 },
  };
  const toRgb = (hex) => { const n = parseInt(hex.slice(1), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; };
  const rgba = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a.toFixed(3)})`;
  const unpack = (p) => ({ base: p.base.map(toRgb), lights: p.lights.map(toRgb), gain: p.gain });

  let current = unpack(PALETTES.green);
  let goal = unpack(PALETTES.green);
  const ease = (from, to, k) => { for (let i = 0; i < 3; i++) from[i] += (to[i] - from[i]) * k; };

  // Each light drifts on its own slow Lissajous path (fractions of the screen).
  const LIGHTS = [
    { x: 0.18, y: 0.22, ax: 0.12, ay: 0.08, fx: 0.07, fy: 0.05, ph: 0.0, r: 0.55, c: 0 },
    { x: 0.82, y: 0.30, ax: 0.10, ay: 0.10, fx: 0.05, fy: 0.07, ph: 1.7, r: 0.50, c: 1 },
    { x: 0.55, y: 0.78, ax: 0.16, ay: 0.08, fx: 0.04, fy: 0.06, ph: 3.1, r: 0.60, c: 2 },
    { x: 0.30, y: 0.95, ax: 0.10, ay: 0.06, fx: 0.06, fy: 0.04, ph: 4.4, r: 0.45, c: 3 },
  ];

  let width = 2, height = 2, level = 0, levelTarget = 0, lastFrame = 0;
  const start = performance.now();

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    width = Math.max(2, Math.floor(canvas.clientWidth * dpr * RENDER_SCALE));
    height = Math.max(2, Math.floor(canvas.clientHeight * dpr * RENDER_SCALE));
    canvas.width = width;
    canvas.height = height;
    draw(performance.now());
  }

  function draw(now) {
    const t = (now - start) / 1000;
    current.lights.forEach((c, i) => ease(c, goal.lights[i], 0.04));
    current.base.forEach((c, i) => ease(c, goal.base[i], 0.04));
    current.gain += (goal.gain - current.gain) * 0.04;
    level += (levelTarget - level) * 0.12;
    const span = Math.max(width, height);

    ctx.globalCompositeOperation = 'source-over';
    const base = ctx.createLinearGradient(0, 0, 0, height);
    base.addColorStop(0, rgba(current.base[0], 1));
    base.addColorStop(0.55, rgba(current.base[1], 1));
    base.addColorStop(1, rgba(current.base[2], 1));
    ctx.fillStyle = base;
    ctx.fillRect(0, 0, width, height);

    ctx.globalCompositeOperation = 'lighter';
    for (const L of LIGHTS) {
      const x = (L.x + L.ax * Math.sin(t * L.fx + L.ph)) * width;
      const y = (L.y + L.ay * Math.cos(t * L.fy + L.ph * 1.3)) * height;
      const r = L.r * span * (0.92 + 0.08 * Math.sin(t * 0.25 + L.ph) + level * 0.1);
      const a = (0.15 + level * 0.1) * current.gain;
      const c = current.lights[L.c];
      const g = ctx.createRadialGradient(x, y, 0, x, y, r);
      g.addColorStop(0, rgba(c, a));
      g.addColorStop(0.45, rgba(c, a * 0.3));
      g.addColorStop(1, rgba(c, 0));
      ctx.fillStyle = g;
      ctx.fillRect(x - r, y - r, r * 2, r * 2);
    }

    ctx.globalCompositeOperation = 'source-over';
    const v = ctx.createRadialGradient(width / 2, height * 0.4, span * 0.2, width / 2, height / 2, span * 0.8);
    v.addColorStop(0, 'rgba(0,0,0,0)');
    v.addColorStop(1, 'rgba(0,0,0,0.7)');
    ctx.fillStyle = v;
    ctx.fillRect(0, 0, width, height);
  }

  function loop(now) {
    if (!document.hidden && now - lastFrame >= FRAME_MS) {
      lastFrame = now;
      draw(now);
    }
    requestAnimationFrame(loop);
  }

  window.addEventListener('resize', resize);
  resize();
  if (!reduceMotion) requestAnimationFrame(loop);

  window.MSBackground = {
    setPalette(name) {
      goal = unpack(PALETTES[name] || PALETTES.green);
      if (reduceMotion) { current = unpack(PALETTES[name] || PALETTES.green); draw(performance.now()); }
    },
    setLevel(v) { levelTarget = Math.max(0, Math.min(1, v || 0)); },
  };
})();
