# Mindscape: genre transfer for recorded music

> Upload a piece of music, pick a genre on a style wheel, and hear it in that genre with three models, while the tune stays recognisable.

**Advanced AI · Group Project II: *Exploring Style Transfer in Music Generation*** · IE University · 2026

**Live site:** <https://dvelascoherruzo.github.io/Mindscape-genre-transfer/>

**Deliverables:** the written report is [`docs/REPORT.md`](docs/REPORT.md). The presentation is [`presentation/`](presentation/): a PPTX that imports into Canva, with speaker notes. The code is this repository.

---

## What this project is

Our answer to the brief: a system that moves the style of one genre onto a piece of music while keeping its structure and melody. We built it **three ways** and compare them side by side on the same inputs:

| Model | What it is | Where it runs |
|---|---|---|
| **Mindscape VAE** (ours) | A content/style variational autoencoder on log-mel spectrograms, trained from scratch (8.05 M parameters). Transfer moves the style code toward a target genre: `z_s' = (1 − s)·z_s + s·target` | **In your browser** (ONNX Runtime Web + Griffin-Lim), or on the server |
| **ACE-Step 1.5 + LoRA** | An open latent diffusion transformer (MIT), fine-tuned with genre LoRA adapters, using its *Cover* task | Its public Hugging Face Space (base model, no LoRA), the GPU server (with the LoRA), or the pre-rendered gallery |
| **MusicGen-Melody** | An autoregressive transformer conditioned on a text prompt and the upload's chromagram | Meta's public Hugging Face Space (15 s, fixed guidance), the GPU server, or the pre-rendered gallery |
| *MIDI baseline* | Basic Pitch transcription → genre arranger with Magenta parts → soundfont (pretrained parts, not trained by us) | In your browser |

All share four genres: **classical, jazz, metal and pop** (12 transfer directions), and one strength control: **Subtle / Balanced / Bold**.

## The site

- **Studio:** upload a clip (or pick a demo clip), choose the target genre and strength on the wheel, choose a method, and press Transform. A/B the result against the original at the same moment. You also see what the VAE's style encoder hears and where your clip moves in its style space. Downloads are named `…_mindscape-<method>-<genre>.wav`.
- **Compare:** 4 sources × 3 targets × 3 models next to a real clip of the target genre, with synced playback.
- **Models:** architecture, data, training and hyperparameter experiments for each model.
- **Results:** notes kept (chroma) against target genre reached (CLAP zero-shot), per model and per direction, with the floor (unchanged input) and the references for scale.
- **About:** how the project maps onto the brief, the literature in short, ethics, licences and credits.

**Every model runs on any upload.** The VAE and the MIDI baseline run on your device and upload nothing. ACE-Step and MusicGen need a GPU: by default the site sends the clip to their public **Hugging Face Spaces** (free, with a small daily GPU quota per visitor; a free Hugging Face token raises it). The Studio's **Run on** switch moves them to the team's own **model server** instead (`server/`, e.g. on a free Colab GPU), which runs the LoRA and every strength preset. The site says where a clip goes before it sends it. Demo clips also come with the pre-rendered gallery.

## Repository layout

```
.
├── README.md                       ← you are here
├── docs/
│   ├── REPORT.md                   ← the written report: data, architectures, experiments, embeddings, transfer, evaluation, ethics
│   ├── CONSTITUTION.md             ← ids, presets, API, schemas and rules shared by site, server and scripts
│   ├── LITERATURE_REVIEW.md        ← literature review (84 refs) · _Extended (157 refs) · LIT_REVIEW_SUMMARY.md
│   ├── PLANNING_SUMMARY.md         ← plan v3
│   └── AGENTS.md                   ← instructions for AI coding assistants
├── model/                          ← the Mindscape VAE: data, training, evaluation, transfer (see model/README.md)
│   └── vae/export_web.py           ← exports the trained VAE to ONNX + vae_meta.json for the site
├── presentation/                   ← the slide deck (PPTX, imports into Canva) + its generator and speaker notes
├── server/                         ← optional FastAPI model server + Colab notebook (see server/README.md)
├── scripts/
│   ├── build_demo.py               ← builds the gallery (MP3s), metrics.json and manifest.json
│   ├── check_site.py               ← consistency checks run on every PR
│   └── parity/                     ← JS vs PyTorch parity test for the in-browser VAE
├── site/                           ← the static site (GitHub Pages), see site/README.md
│   ├── index.html, css/, js/       ← js/config.js is the single source of genres, presets and methods
│   ├── js/vae/                     ← the VAE in a Web Worker (mel, ONNX, Griffin-Lim)
│   ├── models/vae/                 ← encoder.onnx, decoder.onnx, vae_meta.json
│   └── demo/                       ← manifest.json, metrics.json, audio/ (MP3 gallery)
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

ACE-Step and MusicGen run live on Hugging Face with no setup. For the team's LoRA, MusicGen's strength presets or no quota, start the model server (see [server/README.md](server/README.md)). The easiest way is the Colab notebook [`server/colab/Mindscape_model_server.ipynb`](server/colab/Mindscape_model_server.ipynb), which prints a link that opens the site already connected.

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

- **Gallery audio.** `site/demo/audio/` publishes 29-second excerpts from the **GTZAN** genre collection (Tzanetakis & Cook, 2002) and model outputs made from them, for **non-commercial teaching and research**. Rights stay with the rights holders, and we take clips down on request. The styled clips are generated by the three models above.
- **Training data** stays outside git: MusicNet, Kaggle music_midi_dataset, metal-midi and Lakh MIDI for the VAE (the pop, metal and jazz MIDI are arrangements of copyrighted songs, used for training only); GTZAN for the diffusion track. Model checkpoints (`*.pt`) are not committed.
- **Model licences:**
  - ACE-Step 1.5: MIT;
  - MusicGen: code MIT, weights CC BY-NC 4.0 (non-commercial);
  - BigVGAN: MIT;
  - LAION-CLAP (judge): CC0 / Apache-2.0;
  - ONNX Runtime Web: MIT.
- **MIDI baseline** (loaded from CDNs at run time):
  - Basic Pitch (Spotify, Apache-2.0);
  - Magenta.js (Google, Apache-2.0);
  - the FluidR3_GM soundfont (CC BY 3.0);
  - lamejs (LGPL-3.0), @tonejs/midi (MIT), TensorFlow.js (Apache-2.0).
- **Fonts:** Geist and Geist Mono (SIL Open Font License), via Google Fonts.
- **Code licence:** not chosen yet (all rights reserved until the team decides).

## Team

*[Group member names and roles]* · Advanced AI, IE University, 2026.

## Acknowledgements

This project builds on open research and tools including ACE-Step, MusicGen/AudioCraft, BigVGAN, LAION-CLAP, ONNX Runtime, Basic Pitch, Magenta, MusicNet, the Lakh MIDI dataset and GTZAN. Full references are in the [literature review](docs/LITERATURE_REVIEW.md#references).
