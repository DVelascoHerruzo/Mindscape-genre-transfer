/* Small SVG charts for the site. Colours by role (css/style.css): --series-1..3 for the three
   models (validated as a set, all pairs, on the dark surface), --neutral for floor/ceiling marks,
   --seq-* for magnitude, text always in text tokens. Every chart has a hover tooltip and an
   aria-label; the Results view also ships a table view.

     MSCharts.bars(el, rows, opts)        single-series horizontal bars (detected genre)
     MSCharts.styleMap(el, data)          VAE style space: target genre highlighted, others gray
     MSCharts.scatter(el, data)           notes kept vs target style, one dot per output
     MSCharts.heatTable(el, data)         direction × direction table with sequential shading */
(function () {
  'use strict';

  const NS = 'http://www.w3.org/2000/svg';
  const fmt2 = (v) => (v == null || isNaN(v) ? '–' : v.toFixed(2));

  function el(tag, attrs, parent, text) {
    const e = document.createElementNS(NS, tag);
    Object.entries(attrs || {}).forEach(([k, v]) => e.setAttribute(k, v));
    if (text != null) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }

  /* One shared tooltip. */
  let tip = null;
  function tooltip() {
    if (!tip) {
      tip = document.createElement('div');
      tip.className = 'viz-tip';
      tip.setAttribute('role', 'status');
      document.body.appendChild(tip);
    }
    return tip;
  }
  function showTip(evt, html) {
    const t = tooltip();
    t.innerHTML = html;
    t.classList.add('is-on');
    const r = t.getBoundingClientRect();
    let x = evt.clientX + 14, y = evt.clientY + 14;
    if (x + r.width > window.innerWidth - 8) x = evt.clientX - r.width - 14;
    if (y + r.height > window.innerHeight - 8) y = evt.clientY - r.height - 14;
    t.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
  }
  function hideTip() { if (tip) tip.classList.remove('is-on'); }
  function hover(target, html) {
    target.addEventListener('pointermove', (e) => showTip(e, typeof html === 'function' ? html() : html));
    target.addEventListener('pointerleave', hideTip);
    target.addEventListener('focus', (e) => {
      const b = target.getBoundingClientRect();
      showTip({ clientX: b.right, clientY: b.top }, typeof html === 'function' ? html() : html);
    });
    target.addEventListener('blur', hideTip);
  }

  /* ---------- bars ---------- */
  function bars(host, rows, opts) {
    opts = opts || {};
    host.innerHTML = '';
    const W = 300, row = 26, labelW = 74, valueW = 40, H = rows.length * row;
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, class: 'viz viz-bars', role: 'img',
      'aria-label': (opts.title || 'Bars') + ': ' + rows.map((r) => `${r.label} ${Math.round(r.value * 100)}%`).join(', ') }, host);
    const span = W - labelW - valueW;
    rows.forEach((r, i) => {
      const y = i * row;
      el('text', { x: 0, y: y + row / 2 + 4, class: 'viz-label' }, svg, r.label);
      el('rect', { x: labelW, y: y + row / 2 - 1, width: span, height: 2, rx: 1, class: 'viz-track' }, svg);
      const w = Math.max(2, span * Math.max(0, Math.min(1, r.value)));
      const bar = el('rect', { x: labelW, y: y + 5, width: w, height: row - 10, rx: 4,
        class: 'viz-bar' + (r.highlight ? ' is-hi' : ''), tabindex: 0 }, svg);
      el('text', { x: labelW + w + 6, y: y + row / 2 + 4, class: 'viz-value' }, svg, Math.round(r.value * 100) + '%');
      hover(bar, `<b>${r.label}</b> ${(r.value * 100).toFixed(1)}%`);
    });
  }

  /* ---------- style map ---------- */
  function styleMap(host, d) {
    host.innerHTML = '';
    const W = 320, H = 220, pad = 18;
    const pts = [];
    d.examples.forEach((g) => g.forEach((p) => pts.push(p)));
    d.centroids.forEach((p) => pts.push(p));
    [d.point, d.moved, d.targetPoint].forEach((p) => { if (p) pts.push(p); });
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const sx = (v) => pad + ((v - x0) / (x1 - x0 || 1)) * (W - 2 * pad);
    const sy = (v) => H - pad - ((v - y0) / (y1 - y0 || 1)) * (H - 2 * pad);
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, class: 'viz viz-map', role: 'img',
      'aria-label': 'Style map: the VAE style embeddings of 8 training pieces per genre, projected to 2-D. ' +
        (d.point ? 'Your clip and where the chosen strength moves it are marked.' : '') }, host);
    el('rect', { x: 0.5, y: 0.5, width: W - 1, height: H - 1, rx: 10, class: 'viz-frame' }, svg);
    d.genres.forEach((g, gi) => {
      const on = g.id === d.target;
      d.examples[gi].forEach((p, k) => {
        const c = el('circle', { cx: sx(p[0]), cy: sy(p[1]), r: on ? 4.5 : 3.5, class: on ? 'viz-dot is-target' : 'viz-dot is-other' }, svg);
        hover(c, `<b>${g.label}</b> training piece ${k + 1}${d.defaultExample && d.defaultExample[gi] === k ? ' (the typical one)' : ''}`);
      });
    });
    d.genres.forEach((g, gi) => {
      const p = d.centroids[gi];
      el('text', { x: sx(p[0]), y: sy(p[1]) - 9, class: 'viz-map-label' + (g.id === d.target ? ' is-target' : ''), 'text-anchor': 'middle' }, svg, g.label);
    });
    if (d.point && d.moved) {
      el('line', { x1: sx(d.point[0]), y1: sy(d.point[1]), x2: sx(d.moved[0]), y2: sy(d.moved[1]), class: 'viz-move' }, svg);
    }
    if (d.point) {
      const c = el('circle', { cx: sx(d.point[0]), cy: sy(d.point[1]), r: 6, class: 'viz-you', tabindex: 0 }, svg);
      hover(c, '<b>Your clip</b> as the VAE hears it (average style)');
    }
    if (d.moved) {
      const c = el('circle', { cx: sx(d.moved[0]), cy: sy(d.moved[1]), r: 6, class: 'viz-moved', tabindex: 0 }, svg);
      hover(c, `<b>After the transfer</b> (strength ${Math.round((d.strength || 0) * 100)}%)`);
    }
  }

  /* ---------- trade-off scatter ---------- */
  function scatter(host, d) {
    host.innerHTML = '';
    const W = 560, H = 340, L = 46, R = 14, T = 14, B = 40;
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, class: 'viz viz-scatter', role: 'img', 'aria-label': d.label }, host);
    const sx = (v) => L + v * (W - L - R);
    const sy = (v) => H - B - v * (H - T - B);
    for (let i = 0; i <= 4; i++) {
      const v = i / 4;
      el('line', { x1: L, x2: W - R, y1: sy(v), y2: sy(v), class: 'viz-grid' }, svg);
      el('text', { x: L - 8, y: sy(v) + 4, class: 'viz-tick', 'text-anchor': 'end' }, svg, v.toFixed(2));
      el('text', { x: sx(v), y: H - B + 16, class: 'viz-tick', 'text-anchor': 'middle' }, svg, v.toFixed(2));
    }
    el('line', { x1: L, x2: W - R, y1: sy(0), y2: sy(0), class: 'viz-axis' }, svg);
    el('text', { x: (L + W - R) / 2, y: H - 6, class: 'viz-axis-title', 'text-anchor': 'middle' }, svg, d.xLabel);
    el('text', { x: 12, y: (T + H - B) / 2, class: 'viz-axis-title', 'text-anchor': 'middle', transform: `rotate(-90 12 ${(T + H - B) / 2})` }, svg, d.yLabel);
    const draw = (p, cls, html) => {
      const g = el('g', { class: 'viz-pt', tabindex: 0 }, svg);
      el('circle', { cx: sx(p.x), cy: sy(p.y), r: 11, class: 'viz-hit' }, g);
      el('circle', { cx: sx(p.x), cy: sy(p.y), r: 5, class: cls }, g);
      hover(g, html);
    };
    (d.neutral || []).forEach((s) => s.points.forEach((p) => draw(p, 'viz-neutral ' + (s.cls || ''), p.tip)));
    d.series.forEach((s) => s.points.forEach((p) => draw(p, 'viz-series s' + s.slot, p.tip)));
    (d.means || []).forEach((m) => {
      el('circle', { cx: sx(m.x), cy: sy(m.y), r: 9, class: 'viz-mean s' + m.slot }, svg);
    });
  }

  /* ---------- heat table ---------- */
  function heatTable(host, d) {
    host.innerHTML = '';
    const table = document.createElement('table');
    table.className = 'heat';
    const cap = document.createElement('caption');
    cap.textContent = d.caption;
    table.appendChild(cap);
    const head = table.createTHead().insertRow();
    const corner = document.createElement('th');
    corner.innerHTML = '<span class="sr">source → target</span><span aria-hidden="true">from ↓ to →</span>';
    head.appendChild(corner);
    d.cols.forEach((c) => { const th = document.createElement('th'); th.scope = 'col'; th.textContent = c.label; head.appendChild(th); });
    const body = table.createTBody();
    d.rows.forEach((r) => {
      const tr = body.insertRow();
      const th = document.createElement('th');
      th.scope = 'row';
      th.textContent = r.label;
      tr.appendChild(th);
      d.cols.forEach((c) => {
        const td = tr.insertCell();
        const v = d.value(r.id, c.id);
        if (v == null) { td.className = 'heat-na'; td.textContent = '·'; return; }
        const step = Math.max(0, Math.min(6, Math.floor(v * 7)));
        td.className = 'heat-cell q' + step;
        td.textContent = fmt2(v);
        td.tabIndex = 0;
        hover(td, d.tip(r.id, c.id));
      });
    });
    host.appendChild(table);
  }

  window.MSCharts = { bars, styleMap, scatter, heatTable, hideTip, fmt2 };
})();
