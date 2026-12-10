# Mindscape site

The static site for the project: upload a clip, change its genre with three models, compare them, and read how they work. It has no build step: plain HTML, CSS and JavaScript, served as-is by GitHub Pages.

Shared vocabulary, rules and schemas: [`docs/CONSTITUTION.md`](../docs/CONSTITUTION.md). Read it before changing ids, presets, colours, the manifest or the server API.

## Run it locally

```bash
cd site
python -m http.server 8000
# open http://localhost:8000
```

Serve it over http: the VAE and the MIDI baseline run in Web Workers, which browsers do not start from `file://`. Opened from disk, the page still shows the views, but the gallery and the models cannot load.

If downloads stall locally (on our Windows test machine, `python -m http.server` sometimes stopped mid-file on the 16 MB `decoder.onnx`; the worker retries, and Transform retries again), use another static server, e.g. `npx serve site`. GitHub Pages is not affected.

## What runs where

| Method | Runs | How |
|---|---|---|
| **Mindscape VAE** | in the browser, on any upload | `js/vae/`: a Web Worker runs `models/vae/encoder.onnx` and `decoder.onnx` with ONNX Runtime Web 1.31.1 (jsDelivr, WASM). The mel spectrogram, windowing and Griffin-Lim are ported from `model/vae/` and checked against PyTorch (`scripts/parity/`). The first run downloads 32 MB; a 30 s clip takes ≈ 1 s to analyse and ≈ 5–14 s to render (24 or 64 Griffin-Lim iterations) |
| **ACE-Step 1.5 + LoRA** | on any upload: its public Hugging Face Space (default), or a GPU model server you connect | `js/hf.js` → the `ACE-Music/Ace-Step-v1.5` Space (Cover task, **base model, no LoRA**), or `js/server.js` → `server/` (FastAPI, with the LoRA). Demo clips also have the pre-rendered gallery |
| **MusicGen-Melody** | on any upload: its public Hugging Face Space (default), or a GPU model server you connect | `js/hf.js` → the `facebook/MusicGen` Space (stereo-melody, first 15 s, fixed guidance), or `js/server.js` → `server/` (every strength preset) |
| *MIDI baseline* | in the browser | `js/midi/`: Basic Pitch transcription → analysis → genre recipe (+ Magenta at Bold) → soundfont render (see below) |

The **Run on** switch under the method cards picks Hugging Face or the GPU server for ACE-Step and MusicGen (kept in `localStorage`). The **Models** button in the top bar opens the same choice with its settings: an optional Hugging Face token (a free account's quota is larger than the anonymous one; kept in `localStorage`, sent only to Hugging Face), or the server address and key. The Spaces run on ZeroGPU, a shared GPU with a small daily quota per visitor, so heavy use needs a token or the server.

To test the Hugging Face route without spending quota, point it at local Gradio apps with the same API: in the console, `MS_CONFIG.hf.models.musicgen.space = 'http://127.0.0.1:7861/'` (a full URL instead of a Space id). A link like `…/?server=https://xyz.trycloudflare.com#key=SECRET`, which the Colab notebook prints, connects it in one click. The key stays in the URL fragment, which the browser never sends to GitHub, and is then removed from the address bar. URL and key are kept in `localStorage`.

**Privacy wording must stay true:** the VAE and the MIDI baseline never upload anything; ACE-Step and MusicGen send the clip to Hugging Face or to the connected server, only on Transform, and the Studio says which before every run.

## Views

| View | Contents | Code |
|---|---|---|
| **Studio** (`#studio`) | Clip (upload or demo clip) · style wheel (target genre, Subtle/Balanced/Bold, centre = original/styled) · transport with A/B at the same position · method cards with live status · Transform · takes with downloads · "what the VAE hears" bars · the VAE style-space map | `js/app.js` |
| **Compare** (`#compare`) | 4 sources × 3 targets × (reference + 3 models), synced playback, notes-kept and sounds-like numbers per cell | `js/views.js` |
| **Models** (`#models`) | Architecture, data, training and hyperparameter experiments for each model + the baseline | `index.html` |
| **Results** (`#results`) | Summary tiles, trade-off scatter, per-direction heat tables, table view, the VAE's own evaluation, conclusions | `js/views.js`, `js/charts.js` |
| **About** (`#about`) | The brief mapped to our work, literature in short, ethics and licences, credits | `index.html` |

Layouts: phone (< 760 px, tab bar at the bottom), tablet (one column), desktop (≥ 1100 px, three-column Studio; `DESKTOP_MQ` in `js/app.js` must match `css/style.css`).

## Data the site reads

| File | Made by | Contents |
|---|---|---|
| `js/config.js` | by hand | **Single source of truth** for genres (ids, labels, palettes), strength presets, methods with their parameter per preset, the genre captions and the Hugging Face Spaces (`hf`). The server reads it too, so keep it strict JSON after `window.MS_CONFIG =` |
| `models/vae/*` | `python -m vae.export_web` in `model/` | ONNX encoder/decoder, normalisation, genre centroids and example styles, the sparse mel filterbank and a 2-D PCA of the style space |
| `demo/manifest.json` | `scripts/build_demo.py` | sources, references and `outputs[model][target]` → MP3 paths, credits |
| `demo/metrics.json` | `scripts/build_demo.py` | per output: chroma with the source, CLAP P(target), VAE classifier P(target), harmonic mean; summaries and judge accuracy |
| `demo/audio/` | `scripts/build_demo.py` | 128 kbps MP3s: `<source>/source.mp3`, `<source>/<model>_<target>.mp3`, `references/<genre>.mp3` |

Every number on the site comes from `demo/metrics.json` (rendered by `js/views.js`) or from `model/README.md` (written into `index.html`). Change them at the source, not on the page.

## Publish on GitHub Pages

**The site is published only when a pull request into `prod` is merged.** The workflow [`.github/workflows/pages.yml`](../.github/workflows/pages.yml) runs on every push to `prod`, checks that the pushed commit is the merge of a pull request, and then uploads `site/`. Its only change is a cache stamp: every `?v=dev` in `index.html` becomes `?v=<commit>`, and the scripts pass that on to their workers, data and model files. Pages lets browsers cache files for 10 minutes, so without the stamp a returning visitor could get the new page with the old CSS and see an empty page. Keep `?v=dev` on every local stylesheet and script you add to `index.html`; `scripts/check_site.py` enforces it. A direct push to `prod` does not deploy; the run shows a "Site not deployed" notice instead. [`site-check.yml`](../.github/workflows/site-check.yml) runs `scripts/check_site.py` and `node --check` on every pull request.

Rules that keep Pages working:

- **Relative URLs only.** The site lives under `/Mindscape-genre-transfer/`, so `/js/app.js` would break while `js/app.js` works. `check_site.py` enforces this.
- **No WAVs and nothing over 100 MB** in `site/`. Audio is MP3.
- Merging `dev` → `prod` publishes the GTZAN gallery clips: they are credited, and get taken down on request.

One-time repository settings:
- **Settings → Pages → Source:** GitHub Actions.
- **Settings → Environments → `github-pages`:** allow the `prod` branch.

## The MIDI pipeline (baseline)

Everything runs in the browser and the audio never leaves the device. The first 30 s are used. Clips with a clear melody and chords work best.

| Step | What happens | Code | Model / library |
|---|---|---|---|
| 1. Audio → MIDI | Decode, resample to 22.05 kHz mono, polyphonic transcription | `js/midi/pipeline.js`, `js/midi/transcribe-worker.js` | **Basic Pitch** (Spotify, Apache-2.0) on TensorFlow.js |
| 2. Analyse | Onsets → tempo → beats → downbeat; key (Krumhansl–Kessler); one chord per beat (templates + Viterbi); skyline melody | `js/midi/analyse.js` | our code |
| 3. MIDI → genre | A recipe per genre writes new parts on the song's beat grid | `js/midi/arranger.js`, `js/midi/genres.js` | our code + **Magenta.js** (Apache-2.0) at Bold |
| 4. MIDI → audio | Offline Web Audio render with soundfont samples and synthesised drums, loudness-matched | `js/midi/render.js`, `js/midi/export.js` | **FluidR3_GM** (CC BY 3.0), **lamejs** (LGPL-3.0), **@tonejs/midi** (MIT) |

Presets:
- *Subtle* re-orchestrates the transcription.
- *Balanced* keeps the melody over a new accompaniment.
- *Bold* adds the Magenta parts: Coconet harmony for classical, ImprovRNN + GrooVAE for jazz, DrumsRNN fills for pop and metal.

The recipes for the other four genres in `genres.js` (ambient, lo-fi, electronic, rock) are kept but not offered, because the models share only classical, jazz, metal and pop.

## Files

| Path | Role |
|---|---|
| `index.html` | All five views, the "where models run" dialog, script order |
| `css/style.css` | Design tokens (surfaces, text, chart colours), layout, wheel, charts, reduced motion |
| `js/config.js` | Genres, presets, methods (shared with the server) |
| `js/app.js` | Routing, Studio state (clip × target × preset × method × route → takes), runs for all four methods, downloads, the Run on switch and the "where models run" dialog |
| `js/views.js` | Compare and Results views from the manifest and metrics |
| `js/charts.js` | SVG bars, style map, scatter and heat tables with tooltips |
| `js/server.js` | Model-server client: connect, health, jobs, polling, deep link |
| `js/hf.js` | Hugging Face client: loads `@gradio/client` on first use, calls the ACE-Step and MusicGen Spaces, Space status, token, quota errors |
| `js/vae/vae.js` · `vae-worker.js` · `vae-core.js` · `dsp.js` | The in-browser VAE (main-thread client, worker, model logic, DSP) |
| `js/player.js` | Two cross-faded `<audio>` elements; switching keeps the position |
| `js/audio-core.js` | Shared Web Audio graph and level meter |
| `js/background.js` | Calm audio-reactive light field; palette follows the genre being heard |
| `js/wheel.js` | The SVG style wheel |
| `js/midi/*` | The MIDI baseline |

**Accessibility:**
- keyboard support for the wheel (Tab, arrows, Enter), method cards (arrows) and every button;
- Space plays or pauses;
- every chart has a text label, hover and focus tooltips, and a table view;
- `prefers-reduced-motion` stops the animations;
- the model colours are checked for colour-vision deficiency, and the heat tables use one blue ramp.

**Console hook:** `MSDebug.state` holds the Studio state.
