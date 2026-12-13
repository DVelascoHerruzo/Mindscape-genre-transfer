# AGENTS.md: Genre-Transfer Web App (guide for AI agents)

> Scope: this whole repository, i.e. the `Advanced AI Project/` folder (the git root). This file lives in `docs/engineering/`. Read fully before acting. Last updated 2026-12-13 (docs reorganised: see §1 and §9).
> **Layout changed on 2026-11-09:** the project moved out of `Advanced AI/Project/` into its own folder, and the review files were renamed (see §1). Older notes and memories may still use the old paths. The status log (§9) keeps the old names as history.
> The `AGENTS.md` in the sibling `Advanced AI/` folder belongs to Assignment I (YOLO object detection) and does not apply here.

---

## 0. TL;DR

- **Project (as built, December 2026):** Mindscape moves a piece of music into another genre (classical, jazz, metal, pop) while keeping its melody. Four approaches: the **VAE** (ours, `model/`), **ACE-Step 1.5 + LoRA** (team fine-tune), **MusicGen-Melody** (as released) and the **Orchestra GPT** (William, `orchestra/`). The static site (`site/`) runs the VAE live in the browser and plays the team's examples of the other three.
- **Start with `docs/PROJECT_OVERVIEW.md`** (the whole project) and `docs/README.md` (the map of every document). The written deliverable is `docs/REPORT.md` plus the team document's sections in `docs/team-document/` (numbered in the team's order).
- **Numbers:** quote only the team's own results (`model/README.md`, `orchestra/work/*.json`, the teammates' notebooks); write *to complete* where they are missing (constitution rule 5.6).
- **Git:** the user commits, pushes and opens pull requests. Never push or sync.
- **History:** `docs/planning/` and `docs/literature/` describe the November plan (classical ↔ rock, three trained components, a MIDI demo). Keep them as they were; the status log (§9) records how the project got to where it is.

---

## 1. Document map

All paths are relative to the repository root.

| File | Owner / audience | Rules |
|---|---|---|
| `README.md` | Public landing page of the GitHub repo | Keep its layout tree, document table and links in sync with this map |
| `docs/planning/Advanced AI Project.md` | Team (likely exported from a shared doc) | Read-only for agents unless asked |
| `docs/literature/LITERATURE_REVIEW.md` | Graders + team (**primary review, v3.1**; was `LITERATURE_REVIEW_SHORT.md` until 2026-11-09) | ≈5.3k-word main body, 84 references, brief-compliance table (§1.5), evidence-graded table (§3.7), models and tools in Appendix A. Keep it short. Keep the section numbering stable, because other docs cite "SR §x" |
| `docs/literature/LITERATURE_REVIEW_Extended.md` | Evidence (v2, extended; was `LITERATURE_REVIEW.md` until 2026-11-09) | Full 157-reference evidence base, model fact sheets in Appendix A. Apply corrections only; don't expand. Other docs cite it as "LR §x" |
| `docs/literature/LIT_REVIEW_SUMMARY.md` | Team (quick reference) | Condensed version of the review. **Update it whenever the full review changes**, and add no claims that aren't in the full review |
| `docs/planning/PLANNING_SUMMARY.md` | Team | Plan v3: mirrors `docs/planning/Advanced AI Project.md` + literature-driven proposals. Update it when plans change |
| `docs/README.md` | Everyone | The map of every document. Keep it in step when a document is added, moved or removed |
| `docs/PROJECT_OVERVIEW.md` | Team, graders, newcomers (since 2026-12-13) | The whole project on one page. Keep its numbers identical to `REPORT.md` and the team document |
| `docs/team-document/` | The team's written document (since 2026-12-13; was `docs/written/`) | One paste-ready section per file, numbered in the team's order (01 introduction … 10 code and notebooks); its `README.md` lists owners and what is still *to complete* |
| `docs/engineering/AGENTS.md` | AI agents (this file) | Keep the status log (§9) current. It is not at the repo root, so harnesses that auto-load a root `AGENTS.md` won't find it; point them here |
| `docs/REPORT.md` | Graders (**the written deliverable**, since 2026-12-12) | Covers every brief item; cites `model/README.md`, `site/demo/metrics.json` and the literature review for its numbers. Keep it in step when results change. Three "To complete" notes are for the team (LoRA data and settings, names) |
| `presentation/` (git-ignored, local only) | Presentation audience | Not in the repository since 2026-12-12; the team's deck is in Canva. A local `build_deck.js` may exist; never commit it or its PPTX |
| `docs/engineering/CONSTITUTION.md` | Site, server and scripts (since 2026-12-10) | **Read before changing ids, presets, colours, the manifest/metrics schemas or the server API.** Genre/preset/method ids, the strength table, the adapter contract, honesty and privacy rules |
| `site/` | Website (static, v2 since 2026-12-10) | Plain HTML/CSS/JS, no build. Read `site/README.md` first. `site/js/config.js` is the single source of genres, presets and methods (the server reads it too). `site/demo/audio/` publishes **credited GTZAN excerpts and model outputs** (user decision 2026-12-10: educational, credited, takedown on request). Never commit WAVs, checkpoints or training data |
| `server/` | Optional FastAPI model server + Colab notebook (since 2026-12-10) | ACE-Step 1.5 + LoRA, MusicGen-Melody and the VAE behind one contract (`server/README.md`). Settings in `presets.yaml` (`presets.lowvram.yaml` below 14 GB). All three backends ran on the local RTX 3080 on 2026-12-11 (`start_local.ps1`); the LoRA path and the Colab notebook are **untested** |
| `model/` | The team's VAE (training, evaluation, `vae/export_web.py`) | `model/README.md`. `model/runs/` is git-ignored; the site and server use `model/runs/demo/best.pt` |
| `.github/workflows/pages.yml` | Deploys `site/` to GitHub Pages **only when a pull request into `prod` is merged** (user requirement, 2026-11-09). Runs on every push to `prod`; a `gate` job checks via the API that the pushed commit is a merged PR's `merge_commit_sha`, otherwise `deploy` is skipped with a notice. No build step (only a `sed` that stamps `?v=dev` → `?v=<commit>` in `site/index.html` for cache-busting), no path filter, no manual dispatch | Don't add other deploy triggers (e.g. `workflow_dispatch`, plain pushes) without asking. The static demo must stay deployable without model outputs |
| `Mindscape-genre-transfer/` | Untracked stray folder: an empty clone of the repo (`.git` only, nothing checked out) | Not part of the project. Don't commit it or work in it; ask the user before deleting it |
| `Group Project - Advanced_AI .pdf` (user's files, not in folder) | Brief | Project II = "Exploring Transfer Style in Music Generation". Deliverables: written document, code, presentation. Its sections 3 and 4 have headings copied from Project I; follow the bullet contents |

---

## 2. Verified technical facts (for planning and the web app)

All facts below were checked on 2026-11-09. Details and citations are in LR Appendix A (`docs/literature/LITERATURE_REVIEW_Extended.md`) and SR Appendix A (`docs/literature/LITERATURE_REVIEW.md`).

| Model | Licence | Genre-transfer entry point | Hardware (vendor figures) |
|---|---|---|---|
| **ACE-Step 1.5** (github.com/ace-step/ACE-Step-1.5) | MIT (code and weights) | task `cover`: `src_audio`, caption, `audio_cover_strength` 0–1 (1.0 = keep structure; 0.2 suggested for style transfer); `reference_audio`; tasks `repaint`, `lego`, `extract`, `complete` (last three: base model only) | DiT-only ≥4 GB; 8–16 GB tier = 2B turbo/sft + 0.6–1.7B LM; cover skips the LM; ~10 GB disk. LoRA example ≈12 GB (8 GB possible but slow, per community reports), so use a teammate's ≥12 GB GPU |
| **Stable Audio 3** (github.com/Stability-AI/stable-audio-3) | Stability AI Community Licence; gated HF download | `model.generate(init_audio=(sr, tensor), init_noise_level=0.1–1.0, prompt=..., duration=...)`; inpainting via `inpaint_audio`, `inpaint_mask_start_seconds`, `inpaint_mask_end_seconds` | Medium: CUDA + **FlashAttention required**, ~6.5 GB peak at 120 s; Small: CPU OK, ≤2 min |
| **Stable Audio Open 1.0** | Community Licence | stable-audio-tools `generate_diffusion_cond(init_audio=..., init_noise_level=...)`; diffusers `initial_audio_waveforms` | ≤47 s |
| **RAVE** (*cut in v3; replaced by the mel-AE*) | Pre-trained collections usually CC BY-NC 4.0 | Train per genre; run input through the model = timbre transfer | Training ≥8 GB GPU, days to weeks; ≥ ~3 h audio per genre |
| **BigVGAN v2 / Vocos** (Track B vocoder) | MIT | Mel-spectrogram → audio for the per-genre AE | BigVGAN v2 has 44 kHz checkpoints; HiFi-GAN is speech-only (don't use) |
| **LAION-CLAP / MERT / MuQ** (probe) | Open | Frozen embeddings → genre probe (style embeddings), CLAP score | Inference only. Use different encoders for steering and for evaluation |
| **MusicGen-Melody / -Style** | Code MIT, **weights CC BY-NC 4.0** | Melody (chroma) or 1.5–4.5 s style excerpt + text | — |

ACE-Step 1.5 ships a **Gradio UI** (`uv run acestep`, port 7860) and a **REST API** (`uv run acestep-api`, port 8001). The hosted fallback is fal.ai `fal-ai/stable-audio-3/medium/audio-to-audio` (paid; parameters: `prompt`, `audio_url`, `init_noise_level` default 0.9, `duration` ≤380, `num_inference_steps` default 8). It is an external service, so **ask the user before sending any audio to it.**

---

## 3. Machine & environment (verified 2026-11-04)

| Item | Value |
|---|---|
| OS / shell | Windows 11 Home; PowerShell 5.1 (no `&&`); Git Bash available |
| GPU | NVIDIA RTX 3080, **10 GB**, driver 610.88; 32 GB RAM; ~190 GB free on C: |
| Existing env | mamba env `advanced_ai`: Python 3.10, **torch 2.14.1+cpu (no CUDA)**. Don't use it for models and don't modify it |
| Project path | `C:\Users\david\OneDrive\Documents\School\Advanced AI Project\` (own folder since 2026-11-09; the repo root). Inside **OneDrive**, path has spaces. Quote paths and use `pathlib`. Keep audio, model weights and caches **outside OneDrive** (e.g., `C:\musicst\`), and point `HF_HOME` there |
| Git | Repo `github.com/DVelascoHerruzo/Mindscape-genre-transfer` (public). Initial commit `f180b9e` (2026-11-09, by the user). Remote branches (checked 2026-11-09): **`dev`** (default) and **`prod`**. The user committed the rename/link fixes as `8f07c3c` ("Document Update") on `dev` and pushed it. They now work on a local feature branch, `Frontend`, branched from `dev`. Flow: feature branch → `dev` → PR into `prod` (which deploys). The local `master` is stale (its upstream no longer exists on the remote). Ask before commits or pushes. Never commit data, weights or copyrighted audio (`.gitignore` covers them) |
| GitHub Pages | **Not enabled** on the new repo (API 404 on 2026-11-09). Deploys happen only on a **merged PR into `prod`** (workflow changed locally 2026-11-09, uncommitted and unpushed). Nothing deploys until (1) Pages is enabled with source "GitHub Actions", (2) the `github-pages` environment allows `prod` if its deployment branches are restricted, and (3) the new workflow reaches `prod` through a merged PR. Setup steps are in `site/README.md` ("Publish on GitHub Pages"). URL once live: <https://dvelascoherruzo.github.io/Mindscape-genre-transfer/> |
| Known risk | FlashAttention (Stable Audio 3 Medium) is hard to install on native Windows. Prefer ACE-Step first; WSL2 is the fallback |

Ask the user before creating environments, installing packages or downloading models (several GB each).

---

## 4. Web application guidance (started 2026-11-09)

**Current implementation (v2, 2026-12-10): one site, three genre-transfer models + a baseline.** Rules and vocabulary: `docs/engineering/CONSTITUTION.md`; developer guide: `site/README.md`.

- **Genres:** classical, jazz, metal, pop (12 directions), the four the team's models share. **Strength:** Subtle / Balanced / Bold, mapped per model in `site/js/config.js`.
- **Methods:**
  - `vae`: the team's model; **runs in the browser** (`site/js/vae/`, ONNX Runtime Web 1.31.1 in a Web Worker, mel + Griffin-Lim ported from `model/vae/`, parity-checked by `scripts/parity/`);
  - `ace-step-lora` and `musicgen`: run only on a connected **GPU model server** (`server/`, Colab notebook + Cloudflare tunnel); without one, the pre-rendered gallery plays;
  - `midi`: the in-browser MIDI pipeline (`site/js/midi/`), kept as a **baseline**.
- **Views:** Studio (upload / demo clip → wheel → method → takes, A/B, downloads, detected-genre bars, style map) · Compare (gallery grid) · Models · Results (`demo/metrics.json`: chroma vs CLAP P(target)) · About (brief mapping, ethics, licences).
- **Design:** the user asked to keep the look but make it contemporary (flat dark surfaces, hairline borders, Geist, calm light field whose palette follows the genre being heard). Chart colours follow the dataviz method: 3 model colours validated for colour-vision deficiency, one blue sequential ramp. The Grieg synth preview was removed.
- **Constraints:** static on GitHub Pages; relative URLs only (`scripts/check_site.py`); the VAE and the MIDI pipeline need http(s), not `file://`; respect `prefers-reduced-motion`; no "AI-generated" labels on the site (AI use is documented in the project docs, user decision 2026-12-10); the privacy text must stay accurate (server runs upload the clip).
- **Rebuilding artefacts:** `python -m vae.export_web` (ONNX + `vae_meta.json`), `scripts/build_demo.py` (gallery MP3s, metrics, manifest), `scripts/check_site.py`.

The guidance below still applies to the optional **local live mode** (upload → model server → result).

**Must-have scope** (from `Advanced AI Project.md`):

- upload a music file;
- style **buttons** or a **prompt**;
- run the transformation;
- play and download the result.

Nice-to-haves (history, sharing, deletion, roles, showcase, deployment, testing, monitoring) come only after the must-haves work.

**Recommended approach** (LR §10):

1. **Stack for live mode:** a small local Python server (FastAPI, or ACE-Step's own REST API behind an adapter) that the static site calls when `API_BASE` is set in `site/js/app.js`. No Gradio UI is needed, because the site is the UI.
2. **Folder for live mode:** `server/` at the repo root, with `app.py`, `backends/` (model adapters), `presets.yaml`, `requirements.txt`, `README.md`.
3. **Adapter interface:** every model behind `transform(input_path, target: str | None, prompt: str | None, strength: float, seed: int | None) -> output_path`.
4. **Build order:**
   - Build a **mock backend** first (returns the input, or a pitch-shifted or filtered copy) so the UI works without a GPU.
   - Then add the ACE-Step backend, calling its REST API or the Python `generate_music`.
   - Then add Stable Audio 3.
5. **Presets:** button → `{prompt, strength, (lora)}` in `presets.yaml`. Keep the values editable, because the evaluation phase will tune them.
6. **Jobs:** generation is slow, so use a queue (Gradio `queue()`, or a background task plus polling). Show progress, and cap uploads (e.g., ≤120 s, ≤20 MB).
7. **Audio I/O:** decode with ffmpeg/torchaudio; resample to the model's rate (ACE-Step 48 kHz; Stable Audio 44.1 kHz); loudness-normalise outputs.
8. **UI:** A/B player (original vs result), download button, the parameters used. *(Per-output "AI-generated" labels were dropped from the site on 2026-12-10: AI use is documented in the project docs.)*
9. **Never** commit audio files or model weights. Delete uploads after processing unless history is explicitly in scope.

---

## 5. Guardrails

1. Stay within the AI scope in §0. If a request implies model training, data pipelines or notebooks, confirm with the user first.
2. Ask before installs, model downloads, `git` operations, sending audio to external APIs, and publishing anything.
3. Don't edit `docs/planning/Advanced AI Project.md` or files outside this repository without being asked.
4. **No unverified citations.** Verify new references (§6) and mark vendor-only claims as such.
5. Use copyrighted songs only on the user's machine. The one exception is the user's 2026-12-10 decision to publish the credited GTZAN gallery in `site/demo/audio/` (educational, credited, takedown on request); don't publish other copyrighted audio without asking.
6. Report honestly: if something fails, say so and show the output.

---

## 6. Verifying references (literature review work)

- arXiv: `Invoke-WebRequest "http://export.arxiv.org/api/query?id_list=<id1>,<id2>&max_results=50"`, then parse titles and authors. One batched request at a time (rate limit about 1 per 3 s).
- Model facts: read the official GitHub README, docs and the Hugging Face model card. Note the date.
- Keep the reference list grouped by topic, as it is now. Add every new in-text citation to it.

---

## 7. Known pitfalls

- **ACE-Step `cover` vs `repaint`:** cover re-renders the whole track in a new style; repaint regenerates a time range.
- **Stable Audio 3 `init_noise_level`:** 1.0 means the input is ignored (pure generation). Genre transfer typically needs mid-to-high values, so tune them per preset.
- **Distilled models** (ACE-Step turbo, Stable Audio 3 post-trained) run without CFG, and guidance-scale settings are ignored.
- **Vocals:** transforming the full mix often garbles lyrics. The decompose-and-keep-vocals pipeline (LR §4) is the documented fix.
- **Evaluation independence:** never tune a model against the same genre classifier used to evaluate it.
- **OneDrive** may lock or upload large files, so keep them outside the project folder.

---

## 8. Open questions for the user

**Resolved 2026-11-09:**
- genres: Classical ↔ Rock first;
- Track B: mel-AE + vocoder;
- vocals: stretch goal;
- web: Gradio MVP (*superseded later the same day by the static demo site in `site/`*);
- time left: 10–14 weeks.

**Still open:**
- exact deadline;
- teammates' GPU specs;
- roles;
- whether to copy `docs/planning/PLANNING_SUMMARY.md` §13 into `docs/planning/Advanced AI Project.md`;
- git: what to do with the stale local `master` branch. Pages deploys only from merged PRs into `prod` (user decision, 2026-11-09);
- whether to delete the stray `Mindscape-genre-transfer/` folder.

---

## 9. Status log (append, newest last)

- **2026-11-04:** v1 docs created, assuming a MIDI-only project. Superseded.
- **2026-11-09:** The user clarified that the project is defined by `Advanced AI Project.md` (audio-upload genre-transfer web app). Rewrote `docs/literature/LITERATURE_REVIEW.md` (v2, audio-first, 157 references with all arXiv IDs API-checked, research questions mapped to plan items), `docs/planning/PLANNING_SUMMARY.md` (plan v2 + proposed changes) and this file. Scope for AI set to the lit review and docs, plus the web app when asked.
- **2026-11-09 (later):** Critical review and rework (plan approved by the user).
  - Created `docs/LITERATURE_REVIEW_SHORT.md` (v3: ≈5k words, 79 refs, all 72 arXiv IDs re-verified, evidence-graded table, new style-embeddings and personalisation sections).
  - Marked the long review as evidence and applied corrections (removed the unverifiable Suno claim, softened the ACE-Step Cover mechanism, verified the Louie et al. N=21).
  - Rewrote `docs/planning/PLANNING_SUMMARY.md` (v3 scope tiers, timeline, honest assessment) and `docs/literature/LIT_REVIEW_SUMMARY.md`.
  - Next: the user reviews; feasibility spikes on the RTX 3080 (team task); web app on request.
- **2026-11-09 (later):**
  - **Short review v3.1:** brief-compliance table (§1.5), symbolic-generation background, tools and libraries section (§2.4); 84 refs, ≈5.3k words.
  - **Plan:** three trained models are now must-haves, with a training plan (PLANNING_SUMMARY §6b) and LoRA promoted to MVP.
  - **Demo site built in `site/`:** Pocket-Bard-style wheel UI, liquid-glass mindscape look, browser-synth preview, manifest for real outputs, deep links.
  - **Verified:** `node --check` on all JS; headless-Chrome DevTools smoke test of every control, including a synthetic upload, at desktop and phone sizes, with 0 JS errors and 0 console warnings.
  - Next: fill `site/demo/manifest.json` with real outputs once the models run; optional local live mode.
- **2026-11-09 (later):** Added a **wide desktop layout (≥1100 px)** to `site/`:
  - three columns: Library | Stage | Listen & compare (the phone's sheet becomes a permanent panel with stat tiles);
  - "How it works" becomes a centred overlay;
  - phone and tablet layouts are unchanged. The breakpoint lives in CSS and in `desktopMQ` (`js/app.js`), and the two must match.
  - Verified with a headless-Chrome test at 1440, 1100, 900 and 390 px: layout, focus/inert handling, Escape-to-close, resize back to phone; 0 errors.
- **2026-11-09 (later):**
  - Preview track changed to Grieg's *In the Hall of the Mountain King* (public domain), with the melody checked against a public MIDI transcription.
  - Added the root `README.md`, `.gitignore` and the Pages workflow.
  - Created the public GitHub repo `mindscape-genre-transfer` and enabled Pages (at the user's request).
- **2026-11-09 (later):**
  - Colour themes now follow the state: green/black (original, default start), black/white (Classical), red/black (Rock). All hardcoded purple/navy tints were removed.
  - The rock arrangement's melody moved from the lead guitar to a bass guitar; power chords went up an octave.
  - Verified with theme screenshots plus the phone and desktop tests; 0 errors. Not yet committed.
- **2026-11-09 (later): repository reorganised by the user.**
  - The project moved from `Advanced AI/Project/` to its own folder, `Advanced AI Project/`, which is now the git root. `AGENTS.md` and `Advanced AI Project.md` moved into `docs/`.
  - New public repo `DVelascoHerruzo/Mindscape-genre-transfer` with branches `dev` (default) and `prod`. Initial commit `f180b9e` includes everything up to the colour-theme entry above.
  - Review files renamed (uncommitted): the short review became `docs/literature/LITERATURE_REVIEW.md`, and the extended one became `docs/literature/LITERATURE_REVIEW_Extended.md`. The "SR"/"LR" citation labels are unchanged.
  - This file was updated to the new layout.
  - **Cross-links fixed** (at the user's request): `README.md` (layout tree, document table, links, Pages URL), `docs/planning/PLANNING_SUMMARY.md`, `docs/literature/LIT_REVIEW_SUMMARY.md`, and the companion/status notes at the top of both reviews. Links inside `docs/` are now same-folder links (e.g. `Advanced%20AI%20Project.md`, `AGENTS.md`).
  - **Pages workflow** now triggers on `prod` instead of `main`. Pages itself still has to be enabled in the GitHub settings.
  - **Nothing committed** (the user said not to commit).
- **2026-11-09 (later): Pages deploys only on merged PRs into `prod`** (user request; "do not push").
  - `pages.yml` rewritten: push to `prod` → `gate` job (looks for a closed PR into `prod` whose `merge_commit_sha` equals the pushed SHA, retrying 3 times) → `deploy` job only if found. Removed the `site/**` path filter and `workflow_dispatch`. The static site is uploaded as it is, so the synth-only demo deploys now.
  - Why not `on: pull_request: types: [closed]`: those runs use the PR merge ref, which can clash with the `github-pages` environment's branch rules. Why not the `commits/{sha}/pulls` endpoint: it only finds merged PRs for commits on the default branch (`dev`).
  - Verified: the YAML parses (PyYAML); the gate script was dry-run against real API data. It found the PR for a real merge commit (actions/deploy-pages PR #440 with `base=main`), and it skipped with a notice for a fake SHA and for our repo (no PRs yet).
  - Docs updated: `site/README.md` (publish steps + one-time settings), `README.md`. Nothing committed or pushed; no GitHub settings changed.
- **2026-11-10: in-browser MIDI pipeline demo** (user request: "MP3 to MIDI, MIDI changed to fit another genre, MIDI to MP3; pretrained models allowed; choose the genres").
  - New `site/js/midi/`:
    - `transcribe-worker.js`: Basic Pitch;
    - `analyse.js`: tempo/beat DP, downbeat, Krumhansl–Kessler key, chords by templates + Viterbi, skyline melody;
    - `arranger.js` + `genres.js`: 8 recipes; presets Subtle = re-orchestration, Balanced = melody + new accompaniment, Bold = + Magenta parts;
    - `models.js`: Magenta wrappers; `render.js`: FluidR3_GM sampler + synth drums + effects; `export.js`: WAV/MP3/MIDI; `pipeline.js`: orchestration.
  - `app.js`: all 8 genres enabled with palettes; upload → pipeline with progress in the wheel centre; downloads; prompt keywords → genre/strength/mood; `GTDebug` console hook. Model pills without outputs are hidden. `player.js` gained a `position` getter.
  - Verified:
    - `node --check` on all JS; a Node unit check of analysis + all 24 arrangements;
    - headless Chrome 157 over CDP on a synthetic *Ode to Joy* (96 BPM, G major, G–Em–C–D). It recovered the tempo, key, downbeat, chords and melody exactly; all 8 genres × 3 presets rendered with the original's length, no NaNs, peaks ≤ −1 dBFS;
    - Coconet, DrumsRNN, GrooVAE and ImprovRNN all ran; MP3 (192 kbps) and MIDI downloads are valid; A/B keeps the position; 0 console errors; `file://` falls back with a message.
  - Not verified: musical quality by ear (needs a human listener).
  - The plan documents (`PLANNING_SUMMARY.md`, the reviews) still describe the audio-diffusion plan and were not changed. Nothing committed.
- **2026-12-10: site v2: three models, connectable server, GitHub Pages** (user request: rework the site around the three models, using the Project II brief; plan approved in plan mode).
  - User decisions:
    - a connectable GPU server (FastAPI + Colab) for ACE-Step and MusicGen;
    - public defaults, configurable in one presets file;
    - publish the GTZAN gallery, credited;
    - keep the look but modernise it;
    - keep the MIDI pipeline as a 4th "baseline" method.
  - New:
    - `docs/engineering/CONSTITUTION.md`;
    - `model/vae/export_web.py` → `site/models/vae/` (ONNX, 32 MB);
    - `site/js/vae/` (the in-browser VAE);
    - `site/js/config.js`, `server.js`, `views.js`, `charts.js`, and rewritten `app.js`, `index.html`, `css/style.css`, `player.js`, `background.js`, `audio-core.js` (`synth.js` removed);
    - `scripts/build_demo.py` (44 MP3s, `metrics.json` with the CLAP judge, `manifest.json`);
    - `scripts/parity/`, `scripts/check_site.py`;
    - `server/` (app, backends vae/musicgen/acestep/mock, `presets.yaml`, README, Colab notebook);
    - `.github/workflows/site-check.yml` (PRs only).
  - `static.yml` deleted: it deployed the repo root (no `index.html`) on every push to `dev`.
  - Verified:
    - model unit tests (91 OK, 6 skipped);
    - ONNX vs PyTorch (≤ 1.7e-6);
    - JS vs PyTorch parity: mel 7.4e-4, transfer 3.7e-5, seeded vocoder exact to 2.1e-4;
    - the server on CPU with the VAE plus mock GPU backends (auth, CORS + PNA preflight, jobs, cleanup);
    - headless Chrome at 1440 px and 390 px: gallery playback and A/B keeping position, VAE on a demo clip and on an upload, MIDI baseline, server jobs through the site, all five views, no horizontal overflow, 0 console errors;
    - `check_site.py` passes.
  - A broken model download on a cold cache made the worker retry downloads (3 attempts), and the Studio now starts the analysis without waiting for the audio element.
  - Demo-set means (12 directions, combined = harmonic mean of CLAP P(target) and chroma): VAE 0.30, ACE-Step 0.23, MusicGen 0.43.
  - **Not verified:** the ACE-Step and MusicGen backends on a real GPU (run the Colab notebook); listening quality.
  - Committed locally on `feature/site-v2`; not pushed (ask first).
- **2026-12-10 (later): no "AI-generated" labels on the site** (user decision: the project already documents its AI use outside the site).
  - Removed from the site: the Takes badge, the "AI" marks in Compare, the toast suffix, the download tooltip, the privacy-note sentence and the About bullet. Removed from the manifest credit and `scripts/build_demo.py`.
  - `docs/engineering/CONSTITUTION.md` §5.1 updated.
  - The GPU-server connection stays, and so do `server/` and the notebook.
  - `model/runs/demo/best.pt` is now the user's original `best.pt.zip` (identical weights; `vae_meta.json` records its sha256 `96bb67e2…`).
- **2026-12-10 (late night): every model runs on any upload from the live site** (user: "we should have the website switch a way to use all models").
  - New Hugging Face route (`site/js/hf.js`, constitution §4.3): the page loads `@gradio/client` 2.9.0 (jsDelivr, pinned, only on first use) and calls the public Spaces `ACE-Music/Ace-Step-v1.5` (Cover, turbo, base model **without** the team's LoRA) and `facebook/MusicGen` (stereo-melody, first 15 s, guidance fixed at 3.0). The clip is sent as WAV.
  - A **Run on** switch (Hugging Face / GPU server) under the method cards, and a **Models** button + dialog with both options: an optional Hugging Face token (localStorage, sent only to Hugging Face), or the server URL/key. Default = Hugging Face unless a server was connected before. Takes from the two routes are kept apart; Hugging Face ACE-Step takes are named "ACE-Step base".
  - Captions moved from `server/presets.yaml` to `site/js/config.js` (`captions`), so the site and the server send the same text; `presets.yaml` can still override them on the server. `check_site.py` checks the captions and the `hf` section.
  - Checked live on 2026-12-10: both Spaces RUNNING on ZeroGPU; CORS allows github.io and localhost. Anonymous calls from this machine: ACE-Step reached the GPU once ("Model not fully initialized" for the XL model), then hit the anonymous daily quota (a run reserves 180 s); MusicGen answered "ZeroGPU client error" twice from Node and once from headless Chrome on the site, so the site tells anonymous visitors to add a token for MusicGen. Other MusicGen Spaces are broken, paused or CPU-only. **Not verified with a real token or a real result**: test it on the live site with a Hugging Face token.
  - Verified locally against Gradio mock Spaces with the real ACE-Step API signature (49 parameters, names identical): both routes produce takes, the values sent are right (cover, strength 0.4 at Balanced, 15 s for MusicGen), quota errors read well, the model retry works, and the full Studio/phone/pages regression has 0 console errors.
- **2026-12-10 (night): the live site looked empty; the live VAE failed.** The user merged PR #8 and then PR #9 into `prod`.
  - Empty page: Pages lets browsers cache files for 10 minutes (`max-age=600`), so a returning browser got the new `index.html` with the old `style.css`, and the fixed background canvas covered the content. Fix: `?v=dev` on every local CSS/JS URL in `index.html`. `app.js`, `vae.js` and `pipeline.js` pass the same query on to their workers and JSON, and `vae-worker.js` passes it to `importScripts` and the model files. `pages.yml` stamps `?v=dev` → `?v=<short sha>` on deploy, and `check_site.py` requires `?v=dev`.
  - VAE "offset is out of bounds": Pages serves `.onnx` gzipped, so `Content-Length` is the compressed size. The worker now collects chunks instead of preallocating from that header.
  - Verified: headless Chrome against a local gzip server, and against the live site after PR #9 (0 errors; VAE, MIDI and the gallery work). The `pages.yml` stamp is committed locally and takes effect on the next merged PR into `prod`; until then the live URLs stay `?v=dev`.
  - The user's model folders and zips hold outputs only: no LoRA weights, which the site doesn't need.
- **2026-12-11: the local RTX 3080 runs all three models as the GPU server.** The user asked to use this computer's GPU.
  - `server/start_local.ps1` starts the server with the ACE-Step 1.5 checkout's Python (`C:\musicst\ACE-Step-1.5\.venv`: torch 2.7.1 + CUDA 12.8). It binds to 127.0.0.1, keeps downloads in `C:\musicst\hf`, picks `presets.lowvram.yaml` below 14 GB of VRAM, and opens the site with `?server=http://localhost:8000`. That link now switches the site's route to the server (`MSServer.linked`). On this network, `uv sync` needs `--system-certs` and Python needs `truststore` (now in `requirements.txt` and injected by `app.py`).
  - Fixes found on the GPU:
    - MusicGen fp16 needs float inputs cast to the model dtype.
    - transformers 4.57 drops MusicGen's melody **and** text conditioning on the first step (with a real or an empty melody the output was bit-identical); `keep_conditioning_on_first_step` fixes it.
    - The VAE backend needed a bundled ffmpeg (`vae.audio.ffmpeg_exe`).
    - ACE-Step + MusicGen resident filled the 10 GB, and ACE-Step's VAE decode fell to the CPU (> 10 min); `presets.lowvram.yaml` offloads both between jobs (idle VRAM ≈ 1.1 GB).
    - ACE-Step Cover ignored the source (chroma ≈ 0.05) because `cover_noise_strength` defaults to 0. A sweep on 4 demo directions (1 seed, turbo, no LoRA) gave mean chroma / CLAP P(target) of 0.28 / 0.40 at 0.2, ≈ 0.37 / ≈ 0.25 at 0.3, 0.61 / 0.21 at 0.4 and 0.78 / 0.20 at 0.5. The team's LoRA gallery averages 0.48 / 0.19. The presets now use 0.4 / 0.3 / 0.2 (server-only; the Space doesn't expose it). Style transfer still depends on the direction: classical→jazz works (≈ 0.7 / 0.7 at 0.4), while metal→classical barely moves at any value that keeps the notes, as in the team's gallery.
  - Jobs now return what they used (`detail`, e.g. the LoRA adapter), and the site names a server ACE-Step take without a LoRA "ACE-Step base", as it does on Hugging Face.
  - Verified: `/health` shows 3 models ready on cuda. Through the API, pop→metal at subtle / balanced / bold gave chroma 0.62 / 0.48 / 0.22 and CLAP 0.04 / 0.25 / 0.65; ACE-Step takes 8–16 s, MusicGen ≈ 52 s, VAE 1–3 s for 30 s. In headless Chrome, the `?server=` link switched the route, both server takes finished, and the full regression had 0 console errors. **Not tested:** the LoRA path (no adapter on this machine) and the Colab notebook.
- **2026-12-12: the written report and the presentation** (user: fulfil the brief's remaining deliverables in `docs/` and start a presentation that imports into Canva).
  - `docs/REPORT.md` is the written document. It follows the brief's roadmap: literature (summary of the review), data and preprocessing, the architectures explored and chosen, training and hyperparameter experiments, style embeddings, the transfer mechanism, evaluation, the codebase, ethics, limitations, references, and appendices with the full ACE-Step Cover sweep and how to reproduce the results. Every number comes from `model/README.md`, `site/demo/metrics.json` or the 2026-12-11 GPU runs. **To complete by the team** (marked in the file): the LoRA training data (§3.2), the LoRA training settings and the gallery's render settings (§5.5), and names and contributions (§13).
  - `presentation/` holds the deck (16 slides at this point; 18 since the entry below) (`Mindscape_presentation.pptx`) with speaker notes on every slide (also in `SPEAKER_NOTES.md`). It is generated by `build_deck.js` (pptxgenjs; screenshots of the site in `assets/`). It is built to import into Canva: fixed hex colours, charts as shapes, Arial. The checks passed: the skill's `validate.py`, a render of every slide through PowerPoint, and a text pass for leftovers. Slide 1 has no team names yet.
  - The site's Models and Results text now reports the measured `cover_noise_strength` finding, instead of "not measured yet".
- **2026-12-12: all three models treated alike, explained through the course notebooks** (user: talk about all 3 models, use the notebooks as reference, follow the project guidelines).
  - `docs/REPORT.md`:
    - §1.3 maps each roadmap item to a section for each model;
    - a new §1.4 places each model in a family studied in the course: VAE (sessions 10–11), latent diffusion with LoRA (sessions 4 and 23), autoregressive transformer (sessions 17 and 21);
    - data (§3.1–3.3), architecture (§4.2–4.4), settings (§5.4–5.6) and style embeddings (§6.1–6.3) now have one subsection per model, and CLAP is §6.4.
  - Architecture facts were checked against the code and configs on this machine, not taken from memory:
    - ACE-Step 1.5 in `C:\musicst\ACE-Step-1.5`: Oobleck VAE, 25 Hz × 64 latents; Qwen3-Embedding-0.6B text encoder; a 24-layer, width-2048 DiT; LoRA on q/k/v/o; flow-matching loss.
    - MusicGen-Melody in the HF cache config and transformers 4.57: 48 layers, width 1536, 4 EnCodec codebooks at 50 Hz, T5-base, a 12-bin chroma prefix, sampling with guidance 3.0.
  - The deck is now 18 slides with one section per model:
    - a new families slide (5), an ACE-Step architecture slide (10) and a MusicGen architecture slide (12);
    - the style-embedding slide (13) covers all three models;
    - each model slide names its course sessions.
    - The old "Two pretrained models" slide is gone.
    - `build_deck.js` takes `DECK_OUT`, because the deck was open in PowerPoint.
  - The team's own Colab notebooks on Google Drive could not be read: the Drive connector needs signing in again. The LoRA "To complete" items (§3.2, §5.5) remain for the team.
- **2026-12-12: the model is called "VAE", and the presentation leaves git** (a teammate's request; the user asked to git-ignore the presentation).
  - "Mindscape VAE" is now "VAE" everywhere: the site label (`config.js`, `index.html`), the server backend docstring, the READMEs, `REPORT.md` and the constitution. "Mindscape" stays the name of the project, the site and the model server.
  - `presentation/` is git-ignored (as are `*.pptx`, `*.ppt` and `*.key`) and was removed from the index with `git rm --cached`; the files stay on disk. The team's deck lives in Canva. Docs that linked to `presentation/` now name the Canva deck.
- **2026-12-13: four approaches; the site plays the team's examples; written sections for the team document** (deadline day. The user: William's orchestra model was missing everywhere; recheck and remake the site, the docs and the presentation; ACE-Step and MusicGen only have example renders, so the site plays them instead of generating).
  - **Git (local, uncommitted):** branch `frontend` tracks `origin/frontend`; `orchestra/` is brought in from `origin/dev` with `git checkout origin/dev -- orchestra` (staged, no merge commit). The user commits and pushes.
  - **Four approaches everywhere.** These are the VAE (ours), ACE-Step 1.5 + LoRA (team fine-tune), MusicGen-Melody and the orchestra GPT (William: a GPT-2 trained from scratch on 986 orchestral MIDI pieces, 3.47 M parameters, `orchestra/`). The in-browser MIDI arranger is gone: it was not one of the team's models.
  - **Site:**
    - The VAE runs live. ACE-Step and MusicGen are examples models: choosing one disables upload, dims the strength ring (`wheel.setPresetsEnabled`), swaps an upload for a demo clip and makes the wheel play that model's example, while the clip's own genre plays the original. The takes list adds the real target-genre clip.
    - The Hugging Face route, the server dialog and the MIDI pipeline were removed (`js/hf.js`, `js/server.js`, `js/midi/`); `js/wav.js` writes WAVs.
    - Models has an Orchestra GPT article. Results shows only the team's evaluations: the VAE (`model/README.md`) and the orchestra test (`orchestra/work/test.json`). The CLAP/chroma scatter and heat tables and the Compare numbers are gone.
    - `check_site.py` now checks that every examples model has every direction, and no longer checks the `hf` config.
    - Verified in headless Chrome at 1440 and 390 px: VAE on a demo clip and an upload, both examples models, the reference clip, every page, with no overflow and 0 console errors.
  - **Docs:**
    - `docs/team-document/` holds paste-ready sections for the team document: `GPT_ORCHESTRA.md` (William's part), `WEB_ARCHITECTURE.md` (David's part), `DEPLOYMENT_STRATEGY.md`, `CONCLUSION.md`, `ETHICS.md`, `LESSONS_LEARNED.md` and `NOTEBOOKS_AND_CODE.md` (teammates' notebook links marked "to complete").
    - README, CONSTITUTION and REPORT describe four approaches. Constitution rule 5.6: the site and the deck quote only the team's own results.
  - **Presentation:** rebuilt in the teammate's structure (intro, objective, audio in deep learning, approaches with results, website architecture, ethics, lessons learned). It uses no CLAP gallery numbers and no cover-noise sweep, and leaves an ACE-Step/MusicGen results slot for the teammates' notebook numbers.
- **2026-12-13 (later): the Orchestra GPT plays on the site** (the user: add the orchestra GPT to the site, make it work, generate examples).
  - **Rebuilt the model from `orchestra/`** on the RTX 3080, outside OneDrive in `C:\musicst\orchestra-run` (its `work/` holds the MIDI, `data.pkl`, `model.pt`; nothing of it is in git).
    - Environment `C:\musicst\orchestra-env`: Python 3.12, torch 2.7.1+cu128, the `pyproject.toml` dependencies, `orchestra` installed with `-e --no-deps`. On Windows `basic-pitch` must be installed with `--no-deps` plus `onnxruntime`: its pip metadata asks for TensorFlow < 2.15.1, which has no Python 3.12 wheel, and it then uses its bundled ONNX model. FluidSynth 2.6.4 is the official Windows build in `C:\musicst\fluidsynth` (put its `bin` on PATH); uv and curl need the system certificates here (`--system-certs`).
    - `orchestra data`: 888 / 49 / 49 pieces, as in William's run, but 59,557 / 2,688 / 3,649 examples (his: 61,158 / 2,751 / 3,728), probably library versions. `orchestra train`: 3 min 20 s; the same size won (big), final validation loss 0.901 (his 0.862). `orchestra evaluate`: tune kept 0.97 (0.949), chord fit 0.75 (0.747), silence 0.13 (0.134), notes per beat 8.26 (7.8), test loss 1.031 (0.981). The site and docs keep quoting William's numbers and mention the rebuild next to them.
  - **Examples:** `scripts/build_orchestra_demo.py` (new) runs the unchanged pipeline on the jazz, metal and pop demo clips → classical (the classical clip is skipped), pads the first beat so the A/B lines up, encodes MP3 128 kb/s to `site/demo/audio/<clip>/orchestra-gpt_classical.mp3` and adds `outputs["orchestra-gpt"]` and `settings["orchestra-gpt"]` to the manifest. Deterministic (seed 0): a second run gave byte-identical files. `scripts/build_demo.py` now keeps these files and entries when it rebuilds the gallery. Check: each output's chroma is closer to its own source (0.78–0.81) than to the other clips (0.58–0.65). Nobody has listened to them yet.
  - **Site:** `config.js` method `orchestra-gpt` (`runs: ["gallery"]`, `targets: ["classical"]`, swatch 4). The Studio moves the wheel to Classical, loads a demo clip that has an example, and says so on other genres and on the classical clip. Compare has a fifth column ("only goes to Classical" elsewhere). `check_site.py` accepts `targets`. Models has "The examples on this site". Verified in headless Chrome (studio, examples, orchestra, compare, upload swap, pages, phone): 0 console errors.
  - **Docs and deck** updated (README, CONSTITUTION §4.3, REPORT §4.5, `docs/team-document/`); deck slides 5, 12, 14 and the closing slide, with a new Studio screenshot.
- **2026-12-13 (last): docs reorganised, project overview, "how it connects" slide** (the user: reorganise the docs following the brief PDF and the team-document structure, add one document about the whole project, a slide on how everything connects, screenshots of the final site).
  - **Layout:** `docs/README.md` (map: which document for what), `docs/PROJECT_OVERVIEW.md` (the whole project on one page, with the "how everything connects" diagram), `docs/team-document/` numbered 01–10 in the teammate's order plus William's and David's parts, deployment and conclusion (`01_INTRODUCTION_AND_OBJECTIVE`, `02_AUDIO_IN_DEEP_LEARNING`, `03_APPROACHES_AND_RESULTS` new; the `docs/written/*` files moved here and renamed `04_ORCHESTRA_GPT` … `10_CODE_AND_NOTEBOOKS`; older log entries above use the pre-move names), `docs/literature/` (the three review files), `docs/planning/` (history), `docs/engineering/` (CONSTITUTION, this file). Links and path strings were updated in 25 files; a link check over `docs/` and the README finds none broken.
  - **Deck:** new slide 14 "How everything connects" (data → model → output → where you see it, one row per approach); website, ethics and lessons renumbered 15–17; 18 slides, `validate.py` passes.
  - **Screenshots** of every page (desktop and phone) and the new slide are in `presentation/screenshots/` (git-ignored). `node --check` and `check_site.py` pass after the move.
  - **Later:** sections 05 (web architecture) and 06 (deployment) shortened for the document (about 1,000 → 640 and 750 → 435 words, same facts and numbers) and given figures in `docs/team-document/figures/`: `fig-web-architecture.png` (5.1), `fig-studio.png` (5.2, a Studio screenshot), `fig-deployment.png` (6.1, where each model runs today and as a product, parameters on a log scale) and `fig-release.png` (6.2). Diagram sources are HTML in `figures/src/`, rendered by `render.sh`.
  - **Later still:** 05 and 06 cut again for the report (about 390 and 430 words per file, slide blocks included), each with a "For the slides (1 slide)" block at the end. 06 now covers how the site connects the models (two ways in: live ONNX or pre-rendered files + manifest; `config.js`; release; why files, not a server) instead of the models themselves. `fig-deployment.png` is now that connection-and-release diagram; `fig-release.png` was merged into it and removed.
- **2026-12-13 (evening): the Mindscape app: `best.pt` on the site, installable site, all four models on the visitor's GPU** (the user: "add best.pt for the site AND make it so the site can be downloaded like a web application … so that people can use their GPUs and the actual models"; chosen: install + local GPU mode; ACE-Step as the base model, labelled, until LoRA adapters are added).
  - **Weights:** `site/models/vae/best.pt` (the user's checkpoint, 32 MB; encoder and decoder match the site's ONNX files within about 1e-6) and `site/models/orchestra/model.pt` (14 MB, the rebuild). The only `.pt` files allowed in git (`.gitignore` exceptions); download links on the Models page.
  - **Server = the app:** `server/app.py` serves `site/` at `http://localhost:8000/`, `/health` reports `app: mindscape` and the GPU, `/jobs` refuses a target outside a model's `targets` (400). New backend `server/backends/orchestra.py` runs `server/orchestra_worker.py` in its own environment (Demucs + Basic Pitch → GPT → FluidSynth). `vae.py` falls back to `site/models/vae/best.pt`.
  - **Launchers:** `Mindscape - Install.bat` → `app/install.ps1` (uv, ACE-Step 1.5, the orchestra environment, FluidSynth, MusicGen weights; about 25 GB) and `Mindscape - Start.bat` → `app/start.ps1`; `app/README.md`. `server/start_local.ps1` removed (replaced).
  - **Site:** "Get the app" button and dialog (`js/app-install.js`), PWA (`manifest.webmanifest`, `icons/`, `sw.js`), `js/local.js` (finds the app at its own address, or from GitHub Pages only after the visitor presses Connect). Models the app has ready become live in the Studio; takes say "on your GPU"; the VAE can run in the browser or on the GPU. `config.js`: orchestra-gpt `runs: ["server", "gallery"]`; `check_site.py` accepts `params: {}`. Constitution §4.5 and privacy rule 2 updated.
  - **Service worker lessons:** do not intercept Range requests (it stalled the audio player when sources switched) or cross-origin requests; keep cache writes alive with `event.waitUntil` (Chrome stops an idle worker after about 30 s and the page's download of the 20 MB VAE broke); no `skipWaiting`/`clients.claim`.
  - **Tested** (RTX 3080, 10 GB): all four models through `/jobs` and through the Studio on an upload, 0 console errors: VAE on GPU about 1 s, ACE-Step 12–15 s, Orchestra 25–38 s, MusicGen 52–54 s. Connect/disconnect from a static copy, a fresh-profile regression of every page, and an offline reload running the VAE. **Not tested:** `app/install.ps1` end to end (the environments here were built by hand).
  - `docs/team-document/` was removed from the working tree by the user after commit `c056658`; its sections 05/06 were not updated for the app.
