/* The Compare and Results views, built from demo/manifest.json and demo/metrics.json.
   MSViews.init({ manifest, metrics, cfg, player }) is called once by app.js. */
(function () {
  'use strict';

  const MODEL_IDS = ['vae', 'ace-step-lora', 'musicgen'];
  const SLOT = { vae: 1, 'ace-step-lora': 2, musicgen: 3 };
  const fmt2 = (v) => (v == null || isNaN(v) ? '–' : Number(v).toFixed(2));
  let ctx = null;

  const genre = (id) => ctx.cfg.genres.find((g) => g.id === id);
  const method = (id) => ctx.cfg.methods.find((m) => m.id === id);
  const row = (source, target, model) => ctx.metrics && ctx.metrics.rows.find((r) => r.source === source && r.target === target && r.model === model);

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
      r.appendChild(cell(m.references[t.id], `Reference · real ${t.label} clip`, row(src.genre, t.id, 'reference'), 'reference'));
      MODEL_IDS.forEach((id) => {
        const url = src.outputs[id] && src.outputs[id][t.id];
        r.appendChild(cell(url, `${method(id).label} · ${genre(src.genre).label} → ${t.label}`, row(src.genre, t.id, id), id));
      });
      grid.appendChild(r);
    });
  }

  function cell(url, title, metric, kind) {
    const c = document.createElement('div');
    c.className = 'cg-cell';
    if (!url) { c.innerHTML = '<span class="fine">not available</span>'; return c; }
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
    if (metric) {
      const notes = kind === 'reference' ? '<span title="A different piece">other piece</span>' : `notes ${fmt2(metric.chroma)}`;
      meta.innerHTML = `<span>${notes}</span><span>sounds like ${fmt2(metric.clap_target)}</span>`;
    }
    c.appendChild(meta);
    if (kind !== 'reference') {
      const a = document.createElement('span');
      a.className = 'ai-dot';
      a.title = 'AI-generated';
      a.textContent = 'AI';
      c.appendChild(a);
    }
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

  /* ---------------- Results ---------------- */
  let heatMetric = 'hm';

  function renderResults() {
    const M = ctx.metrics;
    if (!M) return;
    const tiles = document.getElementById('tiles');
    tiles.innerHTML = '';
    MODEL_IDS.forEach((id) => {
      const s = M.summary[id];
      const t = document.createElement('div');
      t.className = 'tile';
      t.innerHTML = `<p class="tile-k"><span class="swatch s${SLOT[id]}" aria-hidden="true"></span>${method(id).label}</p>
        <p class="tile-v">${fmt2(s.hm)}</p><p class="tile-sub">combined score</p>
        <dl class="tile-dl"><div><dt>Sounds like target</dt><dd>${fmt2(s.clap_target)}</dd></div><div><dt>Notes kept</dt><dd>${fmt2(s.chroma)}</dd></div></dl>`;
      tiles.appendChild(t);
    });
    const floor = document.createElement('div');
    floor.className = 'tile tile-ref';
    floor.innerHTML = `<p class="tile-k">For scale</p>
      <dl class="tile-dl"><div><dt>Unchanged input: sounds like target</dt><dd>${fmt2(M.summary.source.clap_target)}</dd></div>
      <div><dt>Real target clips: sounds like target</dt><dd>${fmt2(M.summary.reference.clap_target)}</dd></div>
      <div><dt>Real target clips: notes shared with source</dt><dd>${fmt2(M.summary.reference.chroma)}</dd></div>
      <div><dt>CLAP judge on the 8 real clips</dt><dd>${M.judges.clap.real_clip_accuracy}</dd></div></dl>`;
    tiles.appendChild(floor);

    // Scatter
    const legend = document.getElementById('scatterLegend');
    legend.innerHTML = MODEL_IDS.map((id) => `<span><i class="swatch s${SLOT[id]}"></i>${method(id).label}</span>`).join('') +
      '<span><i class="swatch s0"></i>Unchanged source · real target clips</span>';
    const tipFor = (r) => `<b>${r.model === 'source' ? 'Unchanged source' : r.model === 'reference' ? 'Real ' + genre(r.target).label + ' clip' : method(r.model).label}</b><br>${genre(r.source).label} → ${genre(r.target).label}<br>notes kept ${fmt2(r.chroma)} · sounds like ${genre(r.target).label} ${fmt2(r.clap_target)}`;
    const pts = (model) => M.rows.filter((r) => r.model === model).map((r) => ({ x: Math.max(0, r.chroma), y: r.clap_target, tip: tipFor(r) }));
    window.MSCharts.scatter(document.getElementById('scatter'), {
      label: 'Scatter of notes kept (x) against CLAP probability of the target genre (y) for every gallery output. Means: ' +
        MODEL_IDS.map((id) => `${method(id).label} notes ${fmt2(M.summary[id].chroma)}, target ${fmt2(M.summary[id].clap_target)}`).join('; '),
      xLabel: 'Notes kept (chroma similarity with the source)',
      yLabel: 'Sounds like the target (CLAP)',
      neutral: [{ points: pts('source') }, { points: pts('reference'), cls: 'is-ref' }],
      series: MODEL_IDS.map((id) => ({ slot: SLOT[id], points: pts(id) })),
      means: MODEL_IDS.map((id) => ({ slot: SLOT[id], x: M.summary[id].chroma, y: M.summary[id].clap_target })),
    });

    renderHeat();
    renderTable();
  }

  function renderHeat() {
    const names = { hm: 'Combined score', clap_target: 'Sounds like the target (CLAP)', chroma: 'Notes kept (chroma)' };
    document.getElementById('heatTitle').textContent = 'Per direction: ' + names[heatMetric].toLowerCase();
    document.querySelectorAll('#heatMetric [data-metric]').forEach((b) => b.setAttribute('aria-checked', String(b.dataset.metric === heatMetric)));
    const grid = document.getElementById('heatGrid');
    grid.innerHTML = '';
    const genres = ctx.cfg.genres.map((g) => ({ id: g.id, label: g.label }));
    MODEL_IDS.forEach((id) => {
      const host = document.createElement('div');
      grid.appendChild(host);
      window.MSCharts.heatTable(host, {
        caption: method(id).label,
        rows: genres, cols: genres,
        value: (s, t) => (s === t ? null : (row(s, t, id) || {})[heatMetric]),
        tip: (s, t) => {
          const r = row(s, t, id);
          return `<b>${method(id).label}</b><br>${genre(s).label} → ${genre(t).label}<br>combined ${fmt2(r.hm)} · sounds like ${fmt2(r.clap_target)} · notes ${fmt2(r.chroma)}`;
        },
      });
    });
  }

  function renderTable() {
    const M = ctx.metrics;
    const label = (m) => (m === 'source' ? 'Unchanged source' : m === 'reference' ? 'Real target clip' : method(m).label);
    const rows = M.rows.map((r) => `<tr><td>${genre(r.source).label} → ${genre(r.target).label}</td><td>${label(r.model)}</td>
      <td>${fmt2(r.chroma)}</td><td>${fmt2(r.clap_target)}</td><td>${fmt2(r.vae_cls_target)}</td><td>${fmt2(r.hm)}</td></tr>`).join('');
    document.getElementById('metricsTable').innerHTML = `<table class="num"><thead><tr><th>Direction</th><th>Output</th><th>Notes kept</th>
      <th>CLAP P(target)</th><th>VAE classifier P(target)*</th><th>Combined</th></tr></thead><tbody>${rows}</tbody></table>
      <p class="fine">* The VAE's own classifier is part of the VAE and was trained on synthesised audio (${M.judges.vae_cls.real_clip_accuracy} real clips right), so it is not an independent judge. Built by <code>scripts/build_demo.py</code> on ${M.generated}.</p>`;
  }

  function init(c) {
    ctx = c;
    document.querySelectorAll('#heatMetric [data-metric]').forEach((b) => b.addEventListener('click', () => { heatMetric = b.dataset.metric; renderHeat(); }));
    if (ctx.manifest) renderCompare();
    renderResults();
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
