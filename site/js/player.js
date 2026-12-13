/* A/B player: two <audio> elements cross-faded through the shared graph. Switching source keeps
   the playback position, so original ↔ styled ↔ another model compares the same moment.

     MSPlayer.setSource(url, {label})   switch (keeps position, 120 ms crossfade)
     MSPlayer.play() / pause() / toggle() / seek(seconds)
     MSPlayer.on('state'|'time', fn)                                                   */
(function () {
  'use strict';

  const FADE = 0.12;
  const els = [new Audio(), new Audio()];
  els.forEach((el) => { el.preload = 'auto'; el.loop = true; el.crossOrigin = 'anonymous'; });
  let gains = null, active = 0, current = null, playing = false, label = '';
  const handlers = { state: new Set(), time: new Set() };

  function emit(kind) {
    const s = { playing, src: current, label, time: els[active].currentTime || 0, duration: els[active].duration || 0 };
    handlers[kind].forEach((fn) => fn(s));
  }

  function graph() {
    if (gains) return;
    const ctx = window.MSAudio.ensure();
    gains = els.map((el, i) => {
      const g = ctx.createGain();
      g.gain.value = i === active ? 1 : 0;
      ctx.createMediaElementSource(el).connect(g);
      g.connect(window.MSAudio.input);
      return g;
    });
  }

  /* Resolves true once the element knows its duration, false on an error; never hangs (15 s cap). */
  function loaded(el) {
    return new Promise((resolve) => {
      if (el.readyState >= 1) return resolve(true);
      let timer = 0;
      const done = (ok) => () => {
        clearTimeout(timer);
        el.removeEventListener('loadedmetadata', yes);
        el.removeEventListener('error', no);
        resolve(ok);
      };
      const yes = done(true), no = done(false);
      el.addEventListener('loadedmetadata', yes);
      el.addEventListener('error', no);
      timer = setTimeout(() => { const ok = el.readyState >= 1; (ok ? yes : no)(); }, 15000);
    });
  }

  async function setSource(url, opts) {
    opts = opts || {};
    label = opts.label || '';
    if (url === current) { emit('state'); return; }
    const from = els[active];
    const pos = from.currentTime || 0;
    const nextIx = 1 - active;
    const next = els[nextIx];
    current = url;
    if (!url) {
      from.pause();
      playing = false;
      emit('state');
      return;
    }
    next.src = url;
    const ok = await loaded(next);
    if (current !== url) return; // a newer switch won
    if (!ok) { emit('state'); throw new Error('Could not load this audio.'); }
    next.currentTime = opts.restart ? 0 : Math.min(pos, Math.max(0, (next.duration || pos) - 0.05));
    if (playing) {
      graph();
      try { await next.play(); } catch (e) { /* autoplay */ }
      const ctx = window.MSAudio.ctx;
      const t = ctx.currentTime;
      gains[active].gain.setTargetAtTime(0, t, FADE / 3);
      gains[nextIx].gain.setTargetAtTime(1, t, FADE / 3);
      setTimeout(() => { if (els[1 - nextIx] !== next) els[1 - nextIx].pause(); }, FADE * 1000 + 80);
    } else if (gains) {
      gains[active].gain.value = 0;
      gains[nextIx].gain.value = 1;
    }
    active = nextIx;
    emit('state');
  }

  async function play() {
    if (!current) return;
    graph();
    await window.MSAudio.resume();
    gains.forEach((g, i) => { g.gain.value = i === active ? 1 : 0; });
    try { await els[active].play(); playing = true; } catch (e) { playing = false; }
    emit('state');
  }

  function pause() {
    els.forEach((el) => el.pause());
    playing = false;
    emit('state');
  }

  function seek(t) {
    const el = els[active];
    if (el.duration) el.currentTime = Math.max(0, Math.min(el.duration - 0.05, t));
    emit('time');
  }

  els.forEach((el, i) => el.addEventListener('timeupdate', () => { if (i === active) emit('time'); }));

  window.MSPlayer = {
    setSource, play, pause, seek,
    toggle() { return playing ? pause() : play(); },
    stop() { pause(); seek(0); },
    get playing() { return playing; },
    get src() { return current; },
    get time() { return els[active].currentTime || 0; },
    get duration() { return els[active].duration || 0; },
    on(kind, fn) { handlers[kind].add(fn); return () => handlers[kind].delete(fn); },
  };
})();
