# Mindscape constitution

**The rules every part of the project follows, so the site, the server, the models and the documents stay consistent.** Read this before you change any of them. If you have to break a rule, change it here first and say why in the commit.

Last updated: 13 December 2026 (four approaches: VAE, ACE-Step + LoRA, MusicGen, orchestra GPT; the site runs the VAE live and plays the team's ACE-Step, MusicGen and Orchestra GPT examples; the Mindscape app runs all four on the visitor's GPU, §4.5).

---

## 1. What the project is

A system that **changes the genre of a piece of music** while keeping it recognisable, built four ways (§2, Methods), with a web application that shows the work. It is our answer to Project II of the course brief, *Exploring Style Transfer in Music Generation*. The brief asks for:
- a literature review;
- data collection and preprocessing;
- architectures that are explored, chosen and trained, with hyperparameter experiments;
- extracted style embeddings;
- a style-transfer mechanism;
- three deliverables: a written document, code and a presentation.

The site is part of the code and part of the presentation, so it shows the work and does not only demo it (§8).

## 2. Canonical vocabulary

### Genres

The order, ids and labels are fixed. The UI, the server, the manifest and the metrics all use them.

| id | Label | Theme (background palette, accent) |
|---|---|---|
| `classical` | Classical | `mono`: black & white, `#f2f2f2` |
| `jazz` | Jazz | `jazz`: gold & black, `#ffc247` |
| `metal` | Metal | `metal`: red & black, `#ff3b3b` |
| `pop` | Pop | `pop`: pink & black, `#ff5fae` |
| *(original)* | Original | `green`: green & black, `#2ee59d` (the state before any genre is applied; the site starts here) |

That makes 12 directions (source → target, source ≠ target). The VAE checkpoint stores its genres in its own order (`classical, pop, metal, jazz`). **Always map by id, never by index.**

### Methods

| id | Label | What it is | Runs where | Licence |
|---|---|---|---|---|
| `vae` | VAE | Our content/style VAE on log-mel spectrograms, **trained from scratch** (`model/`) + Griffin-Lim (BigVGAN on the server if downloaded) | **Live in the browser** (ONNX) on any clip; in the Mindscape app also on the GPU (PyTorch, `site/models/vae/best.pt`) | our code; BigVGAN MIT |
| `ace-step-lora` | ACE-Step 1.5 + LoRA | Latent diffusion transformer, *Cover* task, with genre LoRA adapters **fine-tuned by the team** | On the site: the team's 12 example renders (demo clips). Rendered on a GPU (team notebooks; the server). Live in the Mindscape app (base model until the LoRA paths are set) | MIT |
| `musicgen` | MusicGen | Autoregressive transformer over EnCodec tokens with text + melody (chroma) conditioning | On the site: the team's 12 example renders (demo clips). Rendered on a GPU. Live in the Mindscape app | code MIT, **weights CC BY-NC 4.0** |
| `orchestra-gpt` | Orchestra GPT | A pop song → a classical orchestra: Demucs + Basic Pitch + librosa read the song, a GPT-2 **trained from scratch** on 986 orchestral MIDI pieces writes the orchestra (`orchestra/`) | On the site: the team's examples toward classical (`targets: ["classical"]`) on the demo clips where it hears a melody. Rendered with `scripts/build_orchestra_demo.py` (GPU for Demucs; FluidSynth). Live in the Mindscape app (`server/backends/orchestra.py`, `site/models/orchestra/model.pt`) | our code; dataset MIT; Demucs MIT; Basic Pitch Apache-2.0 |

Always talk about **four approaches**: two trained from scratch by us (VAE, orchestra GPT), one fine-tuned by the team (ACE-Step + LoRA) and one used as released (MusicGen). The earlier in-browser MIDI arranger was not one of the team's models and has been removed; do not bring it back.

### Strength

There is one control with three presets. Each method maps it to its own parameter. On the site only the VAE uses it: the ACE-Step and MusicGen examples have one take per direction, so the strength ring is dimmed for them.

| Preset | `strength` | `vae`: style mix *s* | `ace-step-lora`: `audio_cover_strength` | `musicgen`: `guidance_scale` |
|---|---|---|---|---|
| `subtle` | 0.4 | 0.4 | 0.6 | 2.0 |
| `balanced` | 0.7 | 0.7 | 0.4 | 3.0 |
| `bold` | 1.0 | 1.0 | 0.2 | 4.5 |

- VAE: `z_s' = (1 − s)·z_s + s·target`. The target is one real training piece's style, by default the genre's most typical (medoid) example; the genre average is the alternative.
- ACE-Step: lower `audio_cover_strength` = more change (the documentation suggests 0.2 for style transfer).
  On the GPU server, `cover_noise_strength` 0.4 / 0.3 / 0.2 (in `server/presets.yaml`, server-only) sets how close to the
  source the diffusion starts. It is what keeps the source's notes: with ACE-Step's default of 0, the output was unrelated
  to the source (chroma ≈ 0.05).
- The numbers live in **`site/js/config.js`**, which the server also reads. Edit them there only.

## 3. Sources of truth

| What | File | Read by |
|---|---|---|
| Genres, methods, presets, strength mapping, limits, links, **genre captions** | `site/js/config.js` (strict JSON after `window.MS_CONFIG =`) | site; `server/` (parses the same file); `scripts/check_site.py` |
| Server-only settings: model ids, LoRA paths and scales, devices (and an optional `captions:` override) | `server/presets.yaml` | server |
| Demo gallery | `site/demo/manifest.json` (built by `scripts/build_demo.py`) | site |
| Demo metrics (automatic CLAP/chroma, kept for the record) | `site/demo/metrics.json` (built by `scripts/build_demo.py`) | the report appendix only |
| Orchestra GPT results | `orchestra/work/training.json`, `orchestra/work/test.json`, `orchestra/music_to_orchestra.ipynb` | site (copied by hand) |
| VAE results (validation/test, sweeps) | `model/README.md` | site (copied by hand; cite the section) |
| VAE web export | `site/models/vae/{encoder,decoder}.onnx`, `vae_meta.json` (built by `python -m vae.export_web`) | site |

**Every number shown on the site must trace back to one of these files.** If a number is not in them, don't show it.

## 4. Contracts

### 4.1 Adapter (server backends)

```python
def transform(input_path: Path, target: str, strength: float, preset: str,
              prompt: str | None, seed: int | None, progress: Callable[[str, float], None]) -> Path  # a WAV
```

- `target` is a genre id.
- `strength` and `preset` come from §2.
- `prompt` is optional free text: it is **appended** to the genre's caption for ACE-Step and MusicGen, and ignored by the VAE.
- An adapter must not keep uploads after it returns.

### 4.2 Server HTTP API (`server/app.py`)

| Method & path | Body / answer |
|---|---|
| `GET /health` | `{ok, version, genres, models: {<id>: {ready, reason?, device?, detail?}}, limits: {max_seconds, max_mb}, auth}` |
| `POST /jobs` | multipart: `file`, `model`, `target`, `preset` (or `strength`), `prompt?`, `seed?` → `202 {id}` |
| `GET /jobs/{id}` | `{id, status: queued\|running\|done\|error, stage, progress 0–1, position?, error?, seconds?, params}` |
| `GET /jobs/{id}/audio` | `audio/wav` once done |

- With `MINDSCAPE_KEY` set, every request except `/health` needs the header `X-Mindscape-Key`.
- CORS allows the Pages origin and localhost, and answers Private-Network-Access preflights.
- Jobs run one at a time.
- Limits: 30 s of audio (longer uploads are cut) and 20 MB per upload.
- Files are deleted when a job's result has been fetched, or after 15 minutes.

### 4.3 Examples models on the site

A method whose `runs` in `config.js` does not include `browser`, and that the Mindscape app does not have ready (§4.5), is played from the gallery, not run:
- choosing it disables upload and the strength ring;
- an uploaded clip is swapped for a demo clip;
- turning the wheel plays `outputs[method][target]` of the current demo clip, and the clip's own genre plays the original;
- the takes list adds the real clip of the target genre (`references`).

A method can list `targets` (the Orchestra GPT: `["classical"]`): the wheel then plays examples only toward those genres, choosing it moves the wheel to its first target and loads a demo clip it has examples for, and the other genres say so instead of playing.

`scripts/check_site.py` checks that every such method has an example for every demo clip and every other genre, or, with `targets`, for every target of each clip it covers. The earlier Hugging Face route (`hf.js`) and the remote-server connection (`server.js`) were removed: the free Spaces had small GPU quotas and no LoRA.

### 4.5 The Mindscape app (the visitor's own GPU)

The server (§4.2) is also the **Mindscape app** (`app/`, `Mindscape - Install.bat` / `Mindscape - Start.bat`). It serves `site/` at `http://localhost:8000/` and listens on 127.0.0.1 only.
- `js/local.js` finds it at the page's own address, or, from GitHub Pages, only after the visitor presses **Get the app → Connect to the app**. Never probe the visitor's machine without that click.
- A model that `/health` reports ready is **live**: upload, strength (when `params` is not empty) and Transform, through `/jobs`. Its takes say "on your GPU". ACE-Step without LoRA paths says "base model, no LoRA".
- `runs` includes `server` for every model the app can run; `params: {}` means the strength does not apply (the Orchestra GPT); `targets` limits the genres on the server too (`/jobs` answers 400).
- The checkpoints the app needs ship with the site: `site/models/vae/best.pt` (the weights of the ONNX files) and `site/models/orchestra/model.pt`. They are the only `.pt` files allowed in git (`.gitignore`).

### 4.4 Gallery manifest (`site/demo/manifest.json`, version 2)

```json
{ "version": 2, "credit": "…", "settings": {"<method>": {…}},
  "references": {"<genre>": "demo/audio/references/<genre>.mp3"},
  "sources": [{ "id": "<genre>", "genre": "<genre>", "title": "…", "seconds": 29.0,
                "audio": "demo/audio/<source>/source.mp3",
                "outputs": {"<method>": {"<target>": "demo/audio/<source>/<method>_<target>.mp3"}} }] }
```

### 4.5 Metrics (`site/demo/metrics.json`, version 1)

`rows[]` = `{source, target, model, chroma, clap_target, vae_cls_target, hm, clap{…}}`, where `model ∈ {source, reference, vae, ace-step-lora, musicgen}`. `summary` holds the means per model. `judges` describes each metric and its accuracy on the 8 real clips.

- `source` and `reference` are the **floor** (unchanged input) and the **ceiling** (a real clip of the target genre).
- `vae_cls_target` is **not independent** for the VAE. Always show it with that warning, or leave it out.

## 5. Honesty rules

1. **AI use is disclosed in the project documentation, not on the site** (user decision, 2026-12-10). The site does not label individual outputs; say plainly which model made a take (take names, Compare columns). Downloads are named `…_mindscape-<method>-<target>.wav`.
2. **Privacy wording must be exact.** The VAE runs on the device and uploads never leave it. The site sends nothing to any other computer: the ACE-Step, MusicGen and Orchestra GPT takes are files rendered by the team, or renders by the Mindscape app on the visitor's own computer (127.0.0.1), and the Studio says so before Transform. If remote generation is ever added back, the site must say where a clip goes before it is sent.
3. **Show caveats next to results:**
   - one clip per direction in the gallery;
   - the VAE was trained on MIDI-synthesised audio;
   - Griffin-Lim sounds phasey;
   - the gallery settings of ACE-Step and MusicGen were not stored with the files;
   - the orchestra GPT's scores are on classical test music, not on songs.
6. **Numbers come from the team's own results.** The site and the presentation quote `model/README.md` (VAE), `orchestra/work/*.json` and the orchestra notebook, and the teammates' ACE-Step and MusicGen notebooks. The automatic CLAP/chroma gallery scores (`site/demo/metrics.json`) and the ACE-Step cover-noise sweep are kept in the repository and the report's appendix, but are not shown on the site or in the presentation.
7. **Copyrighted songs stay private.** The orchestra GPT's songs (`orchestra/songs/`), its outputs (`orchestra/output/`) and the notebook with audio are never published.
4. **No invented claims.** Facts about models come from `docs/literature/LITERATURE_REVIEW.md` (verified references) or the model's own documentation. Unknowns are said to be unknown.
5. **Data and licences:**
   - The gallery's source and reference clips come from GTZAN (published for teaching and research, with credit and a takedown note).
   - The VAE's training MIDI (pop, metal and jazz arrangements of copyrighted songs) is **never** published.
   - MusicGen's weights are non-commercial.
   - BigVGAN was trained partly on MusicNet, so disclose that when it is used.

## 6. Site rules

- **Static and build-free:** plain HTML/CSS/JS, classic scripts plus Web Workers. It is served from `/Mindscape-genre-transfer/` on Pages, so **every URL is relative**.
- Libraries load from pinned CDN versions: onnxruntime-web and Google Fonts. Use no unpinned `@latest`.
- Every local stylesheet and script in `index.html` ends in `?v=dev`; the deploy stamps it with the commit (§7).
- Breakpoints: phone < 760 px; desktop ≥ 1100 px for the three-column Studio. `css/style.css` and `js/app.js` (`DESKTOP_MQ`) must match.
- Accessibility:
  - every control has a label;
  - keyboard support for the wheel and the tabs;
  - Space plays and pauses;
  - `prefers-reduced-motion` stops the animation;
  - contrast ≥ 4.5:1 for text.
- **Look** ("contemporary mindscape"):
  - dark, near-flat translucent surfaces (`--surface`) with 1 px hairline borders;
  - backdrop blur only on floating layers;
  - Geist / Geist Mono type;
  - accent colour only for state (selection, progress, focus);
  - the audio-reactive light field stays calm and low-saturation;
  - no glossy inset highlights, heavy drop shadows or glowing orbs.

## 7. Deployment

- `.github/workflows/pages.yml` publishes `site/` **only when a pull request into `prod` is merged**. Direct pushes to `prod` don't deploy.
- `.github/workflows/site-check.yml` runs `scripts/check_site.py` and `node --check` on pull requests. It never deploys.
- The flow: feature branch → PR into `dev` → PR from `dev` into `prod` → merge (= deploy).
- Large files:
  - ONNX ≈ 32 MB;
  - demo MP3s ≈ 21 MB;
  - each file stays well under GitHub's 100 MB limit;
  - don't commit WAVs, checkpoints or training data (`.gitignore`).

## 8. The brief, mapped to the project

| Brief item | Where it is answered |
|---|---|
| Literature review (techniques, architectures, tools) | `docs/literature/LITERATURE_REVIEW.md`, `docs/REPORT.md` §2; site → About |
| Data collection & preprocessing | `docs/REPORT.md` §3, `model/README.md` (Data), `model/vae/prepare.py`; site → Models |
| Explore / choose / design / train architectures, hyperparameters | `docs/REPORT.md` §4–5, `model/` (VAE: β sweep, pair rate, 6k vs 18k steps), `orchestra/` (GPT size by successive halving, tune-then-memory training), ACE-Step LoRA (team notebooks); site → Models |
| Extract style embeddings | `docs/REPORT.md` §6: VAE style encoder `z_s` (per-genre centroids and examples), the ACE-Step caption embedding reshaped by the LoRA, the MusicGen caption embedding with chroma as content, and CLAP embeddings as an independent judge; site → Studio style map, Models |
| Transfer mechanism | `docs/REPORT.md` §7: VAE `z_s` interpolation; ACE-Step *Cover* + LoRA; MusicGen melody conditioning; site → Studio |
| Evaluation | `docs/REPORT.md` §8, `model/README.md`, `orchestra/work/test.json`, the team notebooks; site → Results |
| Ethics | §5, `docs/REPORT.md` §10; site → About |
| Deliverables: document · code · presentation | `docs/REPORT.md` and the paste-ready sections in `docs/team-document/` · this repo · the presentation (in the team's Canva; not in git) and the site (deep links such as `#compare`, `#results`) |
