# Mindscape constitution

**The rules every part of the project follows, so the site, the server, the models and the documents stay consistent.** Read this before you change any of them. If you have to break a rule, change it here first and say why in the commit.

Last updated: 10 December 2026 (site v2: four genres, three models and a MIDI baseline).

---

## 1. What the project is

A web application that **changes the genre of an uploaded recording** while keeping the piece recognisable. It is our answer to Project II of the course brief, *Exploring Style Transfer in Music Generation*. The brief asks for:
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
| `vae` | Mindscape VAE | Our content/style VAE on log-mel spectrograms, **trained from scratch** (`model/`) + Griffin-Lim (BigVGAN on the server if downloaded) | **In the browser** (ONNX), server, gallery | our code; BigVGAN MIT |
| `ace-step-lora` | ACE-Step 1.5 + LoRA | Latent diffusion transformer, *Cover* task, with genre LoRA adapters **fine-tuned by the team** | GPU server, gallery | MIT |
| `musicgen` | MusicGen | Autoregressive transformer over EnCodec tokens with text + melody (chroma) conditioning | GPU server, gallery | code MIT, **weights CC BY-NC 4.0** |
| `midi` | MIDI baseline | Basic Pitch transcription → re-arrangement (+ Magenta at Bold) → soundfont render. **Pretrained parts only, not trained by us** | In the browser | Apache-2.0 parts, soundfont CC BY 3.0 |

Always call them "the three models" plus "the MIDI baseline". Never present the baseline as one of our trained models.

### Strength

There is one control with three presets. Each method maps it to its own parameter:

| Preset | `strength` | `vae`: style mix *s* | `ace-step-lora`: `audio_cover_strength` | `musicgen`: `guidance_scale` | `midi` |
|---|---|---|---|---|---|
| `subtle` | 0.4 | 0.4 | 0.6 | 2.0 | re-orchestrate the transcription |
| `balanced` | 0.7 | 0.7 | 0.4 | 3.0 | melody + new accompaniment |
| `bold` | 1.0 | 1.0 | 0.2 | 4.5 | + Magenta parts |

- VAE: `z_s' = (1 − s)·z_s + s·target`. The target is one real training piece's style, by default the genre's most typical (medoid) example; the genre average is the alternative.
- ACE-Step: lower `audio_cover_strength` = more change (the documentation suggests 0.2 for style transfer).
- The numbers live in **`site/js/config.js`**, which the server also reads. Edit them there only.

## 3. Sources of truth

| What | File | Read by |
|---|---|---|
| Genres, methods, presets, strength mapping, limits, links | `site/js/config.js` (strict JSON after `window.MS_CONFIG =`) | site; `server/` (parses the same file); `scripts/check_site.py` |
| Server-only settings: prompts/captions, model ids, LoRA paths and scales, devices | `server/presets.yaml` | server |
| Demo gallery | `site/demo/manifest.json` (built by `scripts/build_demo.py`) | site |
| Demo metrics | `site/demo/metrics.json` (built by `scripts/build_demo.py`) | site |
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

### 4.3 Gallery manifest (`site/demo/manifest.json`, version 2)

```json
{ "version": 2, "credit": "…", "settings": {"<method>": {…}},
  "references": {"<genre>": "demo/audio/references/<genre>.mp3"},
  "sources": [{ "id": "<genre>", "genre": "<genre>", "title": "…", "seconds": 29.0,
                "audio": "demo/audio/<source>/source.mp3",
                "outputs": {"<method>": {"<target>": "demo/audio/<source>/<method>_<target>.mp3"}} }] }
```

### 4.4 Metrics (`site/demo/metrics.json`, version 1)

`rows[]` = `{source, target, model, chroma, clap_target, vae_cls_target, hm, clap{…}}`, where `model ∈ {source, reference, vae, ace-step-lora, musicgen}`. `summary` holds the means per model. `judges` describes each metric and its accuracy on the 8 real clips.

- `source` and `reference` are the **floor** (unchanged input) and the **ceiling** (a real clip of the target genre).
- `vae_cls_target` is **not independent** for the VAE. Always show it with that warning, or leave it out.

## 5. Honesty rules

1. **AI use is disclosed in the project documentation, not on the site** (user decision, 2026-12-10). The site does not label individual outputs; say plainly which model made a take (take names, Compare columns). Downloads are named `…_mindscape-<method>-<target>.wav`.
2. **Privacy wording must be exact.** The VAE and the MIDI baseline run on the device, and uploads never leave it. Server methods send the upload to the server the user connected. The site must say which applies before a run.
3. **Show caveats next to results:**
   - one clip per direction in the gallery;
   - the VAE was trained on MIDI-synthesised audio;
   - Griffin-Lim sounds phasey;
   - the CLAP judge is zero-shot (7/8 on the real clips);
   - the gallery settings of ACE-Step and MusicGen were not stored with the files.
4. **No invented claims.** Facts about models come from `docs/LITERATURE_REVIEW.md` (verified references) or the model's own documentation. Unknowns are said to be unknown.
5. **Data and licences:**
   - The gallery's source and reference clips come from GTZAN (published for teaching and research, with credit and a takedown note).
   - The VAE's training MIDI (pop, metal and jazz arrangements of copyrighted songs) is **never** published.
   - MusicGen's weights are non-commercial.
   - BigVGAN was trained partly on MusicNet, so disclose that when it is used.

## 6. Site rules

- **Static and build-free:** plain HTML/CSS/JS, classic scripts plus Web Workers. It is served from `/Mindscape-genre-transfer/` on Pages, so **every URL is relative**.
- Libraries load from pinned CDN versions: onnxruntime-web, Basic Pitch, Magenta.js, lamejs, @tonejs/midi and Google Fonts. Use no unpinned `@latest`.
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
| Literature review (techniques, architectures, tools) | `docs/LITERATURE_REVIEW.md`; site → About |
| Data collection & preprocessing | `model/README.md` (Data), `model/vae/prepare.py`; site → Models |
| Explore / choose / design / train architectures, hyperparameters | `model/` (VAE: β sweep, pair rate, 6k vs 18k steps), ACE-Step LoRA (team notebooks); site → Models |
| Extract style embeddings | VAE style encoder `z_s` (per-genre centroids and examples), CLAP embeddings as an independent judge; site → Studio style map, Models |
| Transfer mechanism | VAE `z_s` interpolation; ACE-Step *Cover* + LoRA; MusicGen melody conditioning; site → Studio |
| Evaluation | `model/README.md`, `site/demo/metrics.json`; site → Results |
| Ethics | §5; site → About |
| Deliverables: document · code · presentation | `docs/` · this repo · the site (deep links such as `#compare`, `#results`) |
