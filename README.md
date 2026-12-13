# Mindscape: genre transfer for recorded music

> Move a piece of music into another genre while the tune stays recognisable, built four ways: two models we trained from scratch (a VAE and an orchestra GPT), a diffusion model we fine-tuned with LoRA, and a melody-conditioned transformer.

**Advanced AI · Group Project II: *Exploring Style Transfer in Music Generation*** · IE University · 2026

**Live site:** <https://dvelascoherruzo.github.io/Mindscape-genre-transfer/>

**Deliverables:** the written report is [`docs/REPORT.md`](docs/REPORT.md); paste-ready sections for the team document are in [`docs/written/`](docs/written/). The presentation is kept in the team's Canva, not in this repository. The code is this repository.

---

## What this project is

Our answer to the brief: a system that moves the style of one genre onto a piece of music while keeping its structure and melody. We built it **four ways**:

| Approach | What it is | On the site |
|---|---|---|
| **VAE** (ours) | A content/style variational autoencoder on log-mel spectrograms, trained from scratch (8.05 M parameters). Transfer moves the style code toward a target genre: `z_s' = (1 − s)·z_s + s·target` | **Runs live in your browser** (ONNX Runtime Web + Griffin-Lim) on any clip |
| **ACE-Step 1.5 + LoRA** | An open latent diffusion transformer (MIT), fine-tuned by the team with genre LoRA adapters, using its *Cover* task | The team's 12 example renders (needs a GPU) |
| **MusicGen-Melody** | An autoregressive transformer conditioned on a genre caption and the input's chromagram | The team's 12 example renders (needs a GPU) |
| **Orchestra GPT** (ours) | A pop song → a classical orchestra: Demucs + Basic Pitch + librosa read the song, and a GPT-2 trained from scratch on 986 orchestral MIDI pieces (3.47 M parameters) writes the orchestra around the melody. See [`orchestra/`](orchestra/) | Described on Models and Results (its test songs are copyrighted, so no audio) |

The three audio models share four genres, **classical, jazz, metal and pop** (12 transfer directions). The orchestra GPT does pop → classical orchestra.

## The site

- **Studio:** upload a clip (or pick a demo clip) and choose the target genre and strength on the wheel. The VAE transforms it in your browser; A/B the result against the original at the same moment. You also see what the VAE's style encoder hears and where your clip moves in its style space. Choosing **ACE-Step + LoRA** or **MusicGen** turns the wheel into a player for the team's examples: each genre plays that model's take on the demo clip, next to a real clip of the genre.
- **Compare:** 4 sources × 3 targets × 3 audio models next to a real clip of the target genre, with synced playback.
- **Models:** architecture, data and training of all four approaches.
- **Results:** the VAE's evaluation on held-out pieces and the orchestra GPT's test against real composers and a simple rule.
- **About:** how the project maps onto the brief, the literature in short, ethics, licences and credits.

**Nothing is uploaded:** the VAE runs on your device, and the ACE-Step and MusicGen takes are pre-rendered files.

## Repository layout

```
.
├── README.md                       ← you are here
├── docs/
│   ├── REPORT.md                   ← the written report: data, architectures, experiments, embeddings, transfer, evaluation, ethics
│   ├── written/                    ← paste-ready sections: orchestra GPT, web architecture, deployment, ethics, lessons, conclusion
│   ├── CONSTITUTION.md             ← ids, presets, API, schemas and rules shared by site, server and scripts
│   ├── LITERATURE_REVIEW.md        ← literature review (84 refs) · _Extended (157 refs) · LIT_REVIEW_SUMMARY.md
│   ├── PLANNING_SUMMARY.md         ← plan v3
│   └── AGENTS.md                   ← instructions for AI coding assistants
├── model/                          ← the VAE: data, training, evaluation, transfer (see model/README.md)
├── orchestra/                      ← the orchestra GPT: data, training, evaluation, song → orchestra (see orchestra/README.md)
│   └── vae/export_web.py           ← exports the trained VAE to ONNX + vae_meta.json for the site
├── server/                         ← the team's GPU experiment server (FastAPI + Colab); the site does not use it
├── scripts/
│   ├── build_demo.py               ← builds the gallery (MP3s), metrics.json and manifest.json
│   ├── check_site.py               ← consistency checks run on every PR
│   └── parity/                     ← JS vs PyTorch parity test for the in-browser VAE
├── site/                           ← the static site (GitHub Pages), see site/README.md
│   ├── index.html, css/, js/       ← js/config.js is the single source of genres, presets and methods
│   ├── js/vae/                     ← the VAE in a Web Worker (mel, ONNX, Griffin-Lim)
│   ├── models/vae/                 ← encoder.onnx, decoder.onnx, vae_meta.json
│   └── demo/                       ← manifest.json, audio/ (MP3 gallery), metrics.json (kept, not shown)
└── .github/workflows/
    ├── pages.yml                   ← deploys site/ when a PR into prod is merged
    └── site-check.yml              ← checks the site on every PR (never deploys)
```

## Run it locally

```bash
cd site
python -m http.server 8000
# open http://localhost:8000
```

It must be served over http: the VAE runs in a Web Worker, which browsers do not start from `file://`.

The orchestra GPT runs from its own folder: see [orchestra/README.md](orchestra/README.md) (conda environment, `orchestra compose song.mp3`).

## Rebuilding the model artefacts

```bash
# 1. the VAE for the browser (needs model/runs/demo/best.pt, which is not in git)
cd model && python -m vae.export_web --checkpoint runs/demo/best.pt --out ../site/models/vae

# 2. the gallery and metrics (needs the team's output folders and ffmpeg; downloads the CLAP judge)
python scripts/build_demo.py --ace-step <ace-step output folder> --musicgen <musicgen output folder>

# 3. checks
python scripts/check_site.py
python scripts/parity/vae_parity.py --clip site/demo/audio/jazz/source.mp3   # JS vs PyTorch (Node + onnxruntime-web, ORT_WEB=<path>)
```

## Deploying

The site deploys to GitHub Pages **only when a pull request into `prod` is merged** (`pages.yml`). Direct pushes to `prod` don't deploy. Work happens on feature branches → PR into `dev` → PR from `dev` into `prod`. Every PR runs `site-check.yml`.

## Data, audio and licensing

- **Gallery audio.** `site/demo/audio/` publishes 29-second excerpts from the **GTZAN** genre collection (Tzanetakis & Cook, 2002) and model outputs made from them, for **non-commercial teaching and research**. Rights stay with the rights holders, and we take clips down on request. The styled clips are generated by the VAE, ACE-Step + LoRA and MusicGen.
- **Training data** stays outside git: MusicNet, Kaggle music_midi_dataset, metal-midi and Lakh MIDI for the VAE (the pop, metal and jazz MIDI are arrangements of copyrighted songs, used for training only); GTZAN for the diffusion track; drengskapur/midi-classical-music (MIT) for the orchestra GPT. Model checkpoints (`*.pt`) are not committed. The orchestra GPT's test songs and outputs are copyrighted and never published.
- **Model licences:**
  - ACE-Step 1.5: MIT;
  - MusicGen: code MIT, weights CC BY-NC 4.0 (non-commercial);
  - BigVGAN: MIT;
  - ONNX Runtime Web: MIT;
  - orchestra GPT tools: Hugging Face Transformers (Apache-2.0), Demucs (MIT), Basic Pitch (Apache-2.0), librosa (ISC), FluidSynth (LGPL-2.1).
- **Fonts:** Geist and Geist Mono (SIL Open Font License), via Google Fonts.
- **Code licence:** not chosen yet (all rights reserved until the team decides).

## Team

David (website) · William (orchestra GPT) · *(other members and roles: to complete)* · Advanced AI, IE University, 2026.

## Acknowledgements

This project builds on open research and tools including ACE-Step, MusicGen/AudioCraft, BigVGAN, ONNX Runtime, Demucs, Basic Pitch, Hugging Face Transformers, MusicNet, the Lakh MIDI dataset and GTZAN. Full references are in the [literature review](docs/LITERATURE_REVIEW.md#references).
