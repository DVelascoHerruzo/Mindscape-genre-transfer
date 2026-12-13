# Mindscape site

The static site for the project. In the **Studio** our VAE changes the genre of any clip live in the browser, and the examples the team rendered with **ACE-Step 1.5 + LoRA**, **MusicGen** and the **Orchestra GPT** play from the same wheel. **Compare** puts the four models side by side, **Models** explains all four approaches (including the orchestra GPT) and **Results** shows the evaluations of the two models we trained from scratch. There is no build step: plain HTML, CSS and JavaScript, served as-is by GitHub Pages.

Shared vocabulary, rules and schemas: [`docs/engineering/CONSTITUTION.md`](../docs/engineering/CONSTITUTION.md). Read it before changing ids, presets, colours or the manifest.

## Run it locally

```bash
cd site
python -m http.server 8080
# open http://localhost:8080 (port 8000 is the Mindscape app's)
```

Serve it over http: the VAE runs in a Web Worker, which browsers do not start from `file://`. Opened from disk, the page still shows the views, but the gallery and the model cannot load.

If downloads stall locally (on our Windows test machine, `python -m http.server` sometimes stopped mid-file on the 16 MB `decoder.onnx`; the worker retries, and Transform retries again), use another static server, e.g. `npx serve site`. GitHub Pages is not affected.

## What runs where

| Model | On the site | How |
|---|---|---|
| **VAE** (ours) | live, in the browser, on any upload or demo clip | `js/vae/`: a Web Worker runs `models/vae/encoder.onnx` and `decoder.onnx` with ONNX Runtime Web 1.31.1 (jsDelivr, WASM). The mel spectrogram, windowing and Griffin-Lim are ported from `model/vae/` and checked against PyTorch (`scripts/parity/`). The first run downloads 32 MB; a 30 s clip takes ≈ 1 s to analyse and ≈ 5–14 s to render (24 or 64 Griffin-Lim iterations) |
| **ACE-Step 1.5 + LoRA** | the team's 12 examples (4 demo clips × 3 targets) | needs a GPU, so it is not run on the site. Choosing it disables upload and the strength ring; turning the wheel plays the example for that genre, and the clip's own genre plays the original |
| **MusicGen-Melody** | the team's 12 examples | same as ACE-Step |
| **Orchestra GPT** (ours) | 3 examples: the jazz, metal and pop demo clips → classical | a Python pipeline (Demucs, Basic Pitch, a GPT, FluidSynth) in [`orchestra/`](../orchestra/), rendered by `scripts/build_orchestra_demo.py` |

**With the Mindscape app** ([`app/README.md`](../app/README.md)) every model runs live on the visitor's GPU instead, on any clip. `js/local.js` finds the app (the model server, [`server/`](../server/)):
- by itself when the site is served by the app (http://localhost:8000/);
- from GitHub Pages only after **Get the app → Connect to the app**. The choice is remembered.

`/health` says which models are ready. For those, `js/app.js` turns on upload, the strength ring (not for the Orchestra GPT) and Transform, and sends the clip to `/jobs`. The VAE gets a "Run on" choice: this browser (ONNX) or the GPU (PyTorch, `models/vae/best.pt`). ACE-Step without the team's LoRA is labelled "base model, no LoRA".

**Installable.** `manifest.webmanifest`, `icons/` and `sw.js` (registered by `js/app-install.js`) make the site installable:
- Pages, CSS and JS are network-first;
- the VAE's files are cache-first;
- audio streams, other sites, the API and `*.pt` are not cached.

After one VAE run, the installed app transforms clips offline. The cache write is kept inside `event.waitUntil`: without it, Chrome stopped the idle worker after ~30 s and cut the VAE's 16 MB downloads.

**Privacy wording must stay true:** nothing is uploaded anywhere. The VAE runs on the device; the other takes are files that ship with the site, or renders made by the Mindscape app on the visitor's own computer (it listens on 127.0.0.1 only).

## Views

| View | Contents | Code |
|---|---|---|
| **Studio** (`#studio`) | Clip (upload for the VAE, or a demo clip) · style wheel (target genre, Subtle/Balanced/Bold for the VAE, centre = original/styled) · transport with A/B at the same position · model cards · Transform (VAE) · takes with downloads, including a real clip of the target genre · "what the VAE hears" bars · the VAE style-space map | `js/app.js` |
| **Compare** (`#compare`) | 4 sources × 3 targets × (real target clip + 3 models), synced playback | `js/views.js` |
| **Models** (`#models`) | Architecture, data and training for the VAE, ACE-Step + LoRA, MusicGen and the orchestra GPT | `index.html` |
| **Results** (`#results`) | The VAE's evaluation (`model/README.md`), the orchestra GPT's test (`orchestra/work/test.json`), conclusions | `index.html` |
| **About** (`#about`) | The brief mapped to our work, literature in short, ethics and licences, credits | `index.html` |

Layouts: phone (< 760 px, tab bar at the bottom), tablet (one column), desktop (≥ 1100 px, three-column Studio; `DESKTOP_MQ` in `js/app.js` must match `css/style.css`).

## Data the site reads

| File | Made by | Contents |
|---|---|---|
| `js/config.js` | by hand | **Single source of truth** for genres (ids, labels, palettes), strength presets, models with their parameter per preset (`runs` says where each runs: `browser` = live on the site) and the genre captions. Keep it strict JSON after `window.MS_CONFIG =` (the server reads it too) |
| `models/vae/*` | `python -m vae.export_web` in `model/` | ONNX encoder/decoder, normalisation, genre centroids and example styles, the sparse mel filterbank and a 2-D PCA of the style space |
| `demo/manifest.json` | `scripts/build_demo.py` | sources, references and `outputs[model][target]` → MP3 paths, credits |
| `demo/audio/` | `scripts/build_demo.py` | 128 kbps MP3s: `<source>/source.mp3`, `<source>/<model>_<target>.mp3`, `references/<genre>.mp3` |

`demo/metrics.json` (automatic judge scores of the gallery) is kept for the record but not shown: the numbers on the site come from the team's own evaluations, written into `index.html` from `model/README.md` and `orchestra/work/`. Change them at the source, not on the page.

## Publish on GitHub Pages

**The site is published only when a pull request into `prod` is merged.** The workflow [`.github/workflows/pages.yml`](../.github/workflows/pages.yml) runs on every push to `prod`, checks that the pushed commit is the merge of a pull request, and then uploads `site/`. Its only change is a cache stamp: every `?v=dev` in `index.html` becomes `?v=<commit>`, and the scripts pass that on to their workers, data and model files. Pages lets browsers cache files for 10 minutes, so without the stamp a returning visitor could get the new page with the old CSS and see an empty page. Keep `?v=dev` on every local stylesheet and script you add to `index.html`; `scripts/check_site.py` enforces it. [`site-check.yml`](../.github/workflows/site-check.yml) runs `scripts/check_site.py` and `node --check` on every pull request.

Rules that keep Pages working:

- **Relative URLs only.** The site lives under `/Mindscape-genre-transfer/`, so `/js/app.js` would break while `js/app.js` works. `check_site.py` enforces this.
- **No WAVs and nothing over 100 MB** in `site/`. Audio is MP3.
- **Every examples model has every direction.** `check_site.py` checks that ACE-Step and MusicGen have an example for each demo clip and each other genre, that a model with `targets` (the Orchestra GPT → classical) has one for each of its targets on every clip it covers, and that each genre has a reference clip.
- Merging `dev` → `prod` publishes the GTZAN gallery clips: they are credited, and get taken down on request.

One-time repository settings:
- **Settings → Pages → Source:** GitHub Actions.
- **Settings → Environments → `github-pages`:** allow the `prod` branch.

## Files

| Path | Role |
|---|---|
| `index.html` | All five views and the script order |
| `css/style.css` | Design tokens (surfaces, text, model colours), layout, wheel, charts, reduced motion |
| `js/config.js` | Genres, presets, models |
| `js/app.js` | Routing, Studio state (clip × target × preset × model → takes), the VAE run, the examples player, downloads |
| `js/views.js` | The Compare grid from the manifest |
| `js/charts.js` | SVG bars and the style map, with tooltips |
| `js/vae/vae.js` · `vae-worker.js` · `vae-core.js` · `dsp.js` | The in-browser VAE (main-thread client, worker, model logic, DSP) |
| `js/wav.js` | AudioBuffer → 16-bit WAV (uploads and VAE output) |
| `js/player.js` | Two cross-faded `<audio>` elements; switching keeps the position |
| `js/audio-core.js` | Shared Web Audio graph and level meter |
| `js/background.js` | Calm audio-reactive light field; palette follows the genre being heard |
| `js/wheel.js` | The SVG style wheel (`setPresetsEnabled` dims the strength ring for the examples models) |

**Accessibility:**
- keyboard support for the wheel (Tab, arrows, Enter), model cards (arrows) and every button;
- Space plays or pauses;
- every chart has a text label and hover and focus tooltips;
- `prefers-reduced-motion` stops the animations;
- the model colours are checked for colour-vision deficiency.

**Console hook:** `MSDebug.state` holds the Studio state.
