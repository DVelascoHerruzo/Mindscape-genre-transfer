/* The Compare view, built from demo/manifest.json: every gallery output of the four models next to a
   real clip of the target genre. MSViews.init({ manifest, cfg, player }) is called once by app.js.
   (The Results page is static HTML: its numbers come from model/README.md and orchestra/work/test.json.) */
(function () {
  'use strict';

  const MODEL_IDS = ['vae', 'ace-step-lora', 'musicgen', 'orchestra-gpt'];
  const SLOT = { vae: 1, 'ace-step-lora': 2, musicgen: 3, 'orchestra-gpt': 4 };
  let ctx = null;

  const genre = (id) => ctx.cfg.genres.find((g) => g.id === id);
  const method = (id) => ctx.cfg.methods.find((m) => m.id === id);

  /* ---------------- Compare ---------------- */
  let compareSource = 'classical', comparePlaying = null; // url currently playing in the grid

  function renderCompare() {
    const m = ctx.manifest;
    const bar = document.getElementById('compareSources');
    bar.innerHTML = '';
    m.sources.forEach((s) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.setAttribute('role', 'radio');
      b.setAttribute('aria-checked', String(s.id === compareSource));
      b.textContent = 'From ' + genre(s.genre).label;
      b.addEventListener('click', () => { compareSource = s.id; renderCompare(); });
      bar.appendChild(b);
    });
    document.getElementById('compareCredit').textContent = m.credit;

    const src = m.sources.find((s) => s.id === compareSource);
    const srcBtn = document.getElementById('compareSourcePlay');
    srcBtn.onclick = () => playCell(src.audio, 'Source · ' + genre(src.genre).label + ' excerpt', srcBtn);
    markButton(srcBtn, src.audio);

    const grid = document.getElementById('compareGrid');
    grid.innerHTML = '';
    const head = document.createElement('div');
    head.className = 'cg-row cg-head';
    head.innerHTML = '<div class="cg-label">Target</div><div>Real ' + 'target clip</div>' +
      MODEL_IDS.map((id) => `<div><span class="swatch s${SLOT[id]}" aria-hidden="true"></span>${method(id).label}</div>`).join('');
    grid.appendChild(head);
    ctx.cfg.genres.filter((g) => g.id !== src.genre).forEach((t) => {
      const r = document.createElement('div');
      r.className = 'cg-row';
      const label = document.createElement('div');
      label.className = 'cg-label';
      label.innerHTML = `<span class="cg-arrow">${genre(src.genre).label} →</span> <b>${t.label}</b>`;
      r.appendChild(label);
      r.appendChild(cell(m.references[t.id], `Reference · real ${t.label} clip`, 'a different, real piece'));
      MODEL_IDS.forEach((id) => {
        const url = src.outputs[id] && src.outputs[id][t.id];
        const why = method(id).targets && !method(id).targets.includes(t.id) ? 'only goes to ' + method(id).targets.map((g) => genre(g).label).join(', ')
          : method(id).targets ? 'no clear melody in this clip' : 'not available';
        r.appendChild(cell(url, `${method(id).label} · ${genre(src.genre).label} → ${t.label}`, id === 'vae' ? 'our model' : 'team example', why));
      });
      grid.appendChild(r);
    });
  }

  function cell(url, title, note, why) {
    const c = document.createElement('div');
    c.className = 'cg-cell';
    if (!url) { c.innerHTML = `<span class="fine">${why || 'not available'}</span>`; return c; }
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'cg-play';
    b.setAttribute('aria-label', 'Play ' + title);
    b.setAttribute('aria-pressed', 'false');
    b.dataset.url = url;
    b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path class="p" d="M8 5.5v13l10.5-6.5z"/><path class="s" d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z"/></svg>';
    b.addEventListener('click', () => playCell(url, title, b));
    c.appendChild(b);
    const meta = document.createElement('div');
    meta.className = 'cg-meta';
    meta.innerHTML = `<span>${note}</span>`;
    c.appendChild(meta);
    markButton(b, url);
    return c;
  }

  function markButton(b, url) {
    const on = comparePlaying === url && ctx.player.playing;
    b.classList.toggle('is-playing', on);
    b.setAttribute('aria-pressed', String(on));
  }

  async function playCell(url, title) {
    const p = ctx.player;
    if (comparePlaying === url && p.playing) { p.pause(); }
    else {
      comparePlaying = url;
      ctx.onOwn('compare');
      await p.setSource(url, { label: title });
      if (!p.playing) await p.play();
    }
    document.querySelectorAll('#view-compare .cg-play, #compareSourcePlay').forEach((b) => {
      const u = b.dataset.url || (ctx.manifest.sources.find((s) => s.id === compareSource) || {}).audio;
      markButton(b, u);
    });
  }

  function init(c) {
    ctx = c;
    if (ctx.manifest) renderCompare();
    ctx.player.on('state', () => {
      if (ctx.owner() !== 'compare') comparePlaying = null;
      document.querySelectorAll('#view-compare .cg-play').forEach((b) => markButton(b, b.dataset.url));
      const sb = document.getElementById('compareSourcePlay');
      const src = ctx.manifest && ctx.manifest.sources.find((s) => s.id === compareSource);
      if (src) markButton(sb, src.audio);
    });
  }

  window.MSViews = { init };
})();
