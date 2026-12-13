/* Service worker: makes the installed Mindscape work offline: the pages and the VAE (which runs on your own clips).
   - Pages, CSS and JavaScript: network first, so a new deploy is used as soon as it is online; the cache is
     the offline copy. The cache name carries the deploy stamp (sw.js?v=<commit>, see .github/workflows/pages.yml).
   - The VAE (ONNX + meta) and audio fetched as a file: cache first; they only change with a new deploy, whose
     new ?v= makes them new requests.
   - Other sites (ONNX Runtime on jsDelivr, fonts) are left to the browser's HTTP cache: going through this
     worker broke the 29 MB ONNX Runtime download in the VAE's Web Worker on a first visit.
   - Never cached: the Mindscape app's API (/health, /jobs), the PyTorch checkpoints (*.pt), uploads. */
const VERSION = new URL(self.location.href).searchParams.get('v') || 'dev';
const PAGES = 'mindscape-pages-' + VERSION;
const MEDIA = 'mindscape-media-' + VERSION;

// No skipWaiting / clients.claim: a new version takes over the next time Mindscape is opened, never in the
// middle of a page that is downloading the VAE (swapping workers mid-download broke the model's stream).
self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keep = [PAGES, MEDIA];
    for (const name of await caches.keys()) if (name.startsWith('mindscape-') && !keep.includes(name)) await caches.delete(name);
  })());
});

const isMedia = (url) => /\.(onnx|mp3)$/.test(url.pathname) || url.pathname.endsWith('vae_meta.json');
const skip = (url) => /\/(health|jobs)(\/|$)/.test(url.pathname) || /\.pt$/.test(url.pathname);

/* Writing to the cache copies the response body while the page reads it. event.waitUntil keeps this worker
   alive until the copy ends: without it Chrome stopped the idle worker after ~30 s, which cut the page's own
   download of the VAE (16 MB per file) with a "network error". */
function store(event, cacheName, request, res) {
  event.waitUntil(caches.open(cacheName).then((c) => c.put(request, res)).catch(() => {}));
}

async function cacheFirst(event) {
  const request = event.request;
  const hit = await caches.match(request, { ignoreVary: true });
  if (hit) return hit;
  const res = await fetch(request);
  if (res.status === 200) store(event, MEDIA, request, res.clone());
  return res;
}

async function networkFirst(event) {
  const request = event.request;
  try {
    const res = await fetch(request);
    if (res.status === 200) store(event, PAGES, request, res.clone());
    return res;
  } catch (e) {
    const hit = await caches.match(request, { ignoreVary: true }) || (request.mode === 'navigate' && await caches.match('./'));
    if (hit) return hit;
    throw e;
  }
}

self.addEventListener('fetch', (event) => {
  const request = event.request;
  // Audio elements stream with byte ranges: those always go to the network (answering them from the cache
  // stalled the player when it switched sources), so offline the app plays only clips loaded as files.
  if (request.method !== 'GET' || request.headers.has('range')) return;
  const url = new URL(request.url);
  if (skip(url)) return;
  if (url.origin !== self.location.origin) return;
  event.respondWith(isMedia(url) ? cacheFirst(event) : networkFirst(event));
});
