/* "Get the app" (top bar): install the site as an app (manifest.webmanifest + sw.js), and connect to the
   Mindscape app on this computer, which runs the real models on the visitor's GPU (js/local.js). */
(function () {
  'use strict';

  const CFG = window.MS_CONFIG;
  const local = window.MSLocal;
  const QS = (document.currentScript && new URL(document.currentScript.src).search) || ''; // ?v=<deploy>
  const $ = (s) => document.querySelector(s);
  const NAMES = Object.fromEntries(CFG.methods.map((m) => [m.id, m.short]));
  let deferred = null; // the browser's install prompt, when it offers one

  const standalone = () => window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true;

  /* ---------- install (PWA) ---------- */
  if ('serviceWorker' in navigator && /^https?:$/.test(location.protocol)) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('sw.js' + QS).catch((e) => console.warn('Service worker not registered:', e));
    });
  }
  window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); deferred = e; renderInstall(); });
  window.addEventListener('appinstalled', () => { deferred = null; renderInstall(); });

  function renderInstall() {
    const btn = $('#installBtn'), note = $('#installNote');
    if (!btn) return;
    if (standalone()) { btn.hidden = true; note.textContent = 'Mindscape is installed: you are using the app.'; return; }
    btn.hidden = !deferred;
    const safari = /^((?!chrome|android|crios|fxios).)*safari/i.test(navigator.userAgent);
    note.textContent = deferred ? '' : safari
      ? 'In Safari: Share → Add to Dock (Mac) or Add to Home Screen (iPhone, iPad).'
      : 'In Chrome or Edge: the install icon at the right of the address bar, or the menu → Install Mindscape.';
  }

  async function install() {
    if (!deferred) return;
    deferred.prompt();
    await deferred.userChoice.catch(() => null);
    deferred = null;
    renderInstall();
  }

  /* ---------- the app on this computer ---------- */
  function renderButton() {
    const s = local.status, h = local.health;
    const ready = h && h.models ? Object.values(h.models).filter((m) => m.ready).length : 0;
    $('#appDot').className = 'app-dot ' + (s === 'online' ? (ready ? 'on' : 'wait') : s === 'checking' ? 'wait' : s === 'error' ? 'err' : '');
    $('#appBtnLabel').textContent = s === 'online' ? `GPU: ${ready} model${ready === 1 ? '' : 's'}` : 'Get the app';
    $('#appBtn').title = s === 'online' ? `The Mindscape app is running on ${local.gpu || 'this computer'}` : 'Install Mindscape, or run the real models on your GPU';
  }

  function renderStatus() {
    const s = local.status, h = local.health, box = $('#appStatus');
    $('#appForget').hidden = s === 'off' || local.sameOrigin;
    $('#appConnect').textContent = s === 'online' ? 'Check again' : s === 'error' ? 'Try again' : 'Connect to the app';
    $('#appConnect').disabled = s === 'checking';
    if (s === 'off') { box.innerHTML = ''; return; }
    if (s === 'checking') { box.innerHTML = '<p class="fine">Looking for the Mindscape app on this computer…</p>'; return; }
    if (s === 'error') {
      box.innerHTML = `<p class="app-err">${(h && h.error) || 'Not found.'} Start it with <code>Mindscape - Start.bat</code>, then try again. If the browser asked to let this page reach devices on your network, allow it.</p>`;
      return;
    }
    const rows = Object.entries(h.models || {}).map(([id, m]) => {
      const state = m.ready ? 'ready' : /loading/i.test(m.reason || '') ? 'loading' : 'off';
      const text = m.ready ? (m.device === 'cuda' ? 'ready on the GPU' : `ready (${m.device || 'CPU'})`) : (m.reason || 'not ready');
      return `<li class="app-m ${state}"><span class="app-m-name">${NAMES[id] || id}</span><span class="app-m-state">${text}</span></li>`;
    }).join('');
    box.innerHTML = `<p class="fine">Connected to the app on <b>${local.gpu || 'this computer (no CUDA GPU found)'}</b>. The models it has ready now run on any clip in the Studio.</p><ul class="app-models">${rows}</ul>`;
  }

  function render() { renderButton(); renderStatus(); }

  function open() {
    renderInstall();
    renderStatus();
    $('#appDialog').showModal();
  }

  function bind() {
    $('#appZip').href = CFG.repo + '/archive/refs/heads/prod.zip';
    $('#appBtn').addEventListener('click', open);
    $('#installBtn').addEventListener('click', install);
    $('#appConnect').addEventListener('click', () => local.connect());
    $('#appForget').addEventListener('click', () => local.disconnect());
    $('#appDialog').addEventListener('click', (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }); // backdrop
    local.onChange(render);
    render();
    renderInstall();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bind);
  else bind();
  window.MSApp = { open };
})();
