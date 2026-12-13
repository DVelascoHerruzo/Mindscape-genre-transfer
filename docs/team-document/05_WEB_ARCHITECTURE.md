# Web architecture: the Mindscape site

*David · code: [`site/`](../../site/), [`model/vae/export_web.py`](../../model/vae/export_web.py), [`scripts/`](../../scripts/), [`.github/workflows/`](../../.github/workflows/)*

## Goal

The site lets anyone hear the project without installing anything:
- change the genre of their own clip with **our VAE**;
- compare it with the **ACE-Step + LoRA**, **MusicGen** and **Orchestra GPT** examples the team rendered;
- read how all **four approaches** work and how they scored.

It is a **static site on GitHub Pages**: no server, no build step, no account and no cost.

## What runs where

| Approach | On the site | Why |
|---|---|---|
| **VAE** (ours, 8.05 M parameters) | **Live, in the visitor's browser**, on any upload or demo clip | It is small enough to run on a CPU. Exported to ONNX, it needs no GPU and no server |
| **ACE-Step 1.5 + LoRA** | The team's 12 examples (4 demo clips × 3 target genres), played from the wheel | About 2 billion parameters: it needs a GPU, which a static site does not have |
| **MusicGen-Melody** | The team's 12 examples | About 1.5 billion parameters, also GPU-only; its weights are non-commercial (CC BY-NC 4.0) |
| **Orchestra GPT** (ours) | The team's 3 examples (the jazz, metal and pop demo clips → classical), played from the wheel | Its pipeline (Demucs on a GPU, Basic Pitch, FluidSynth) is Python-only; it only writes toward classical, so `config.js` gives it `"targets": ["classical"]` |

```
GitHub Pages (static files in site/)
┌──────────────────────────────────────────────────────────────────────────────────┐
│ index.html · css/style.css · js/*.js                                               │
│                                                                                    │
│ Studio:  upload or demo clip ─► decode (Web Audio) ─► first 30 s                    │
│   ├─ VAE (live)    ─► Web Worker: ONNX Runtime Web (WASM)                           │
│   │                   mel spectrogram ─► encoder.onnx ─► mix style ─► decoder.onnx  │
│   │                   ─► Griffin-Lim (JavaScript) ─► WAV                            │
│   └─ ACE-Step / MusicGen / Orchestra GPT (examples)                                 │
│                    ─► demo/audio/<clip>/<model>_<genre>.mp3                         │
│ Compare: 4 clips × 3 targets × (real clip + 4 models), synced playback              │
│ Models · Results · About: static pages                                              │
└──────────────────────────────────────────────────────────────────────────────────┘
        nothing is uploaded: every computation happens on the visitor's device
```

## The VAE in the browser

1. **Export.** `python -m vae.export_web` (in `model/`) exports the encoder and the decoder to ONNX (opset 17), together with what the browser needs: the normalisation statistics, the sparse mel filterbank, the genre centroids, one real "typical" style per genre and a 2-D PCA of the style space. Total download: 32 MB, on first use only.
2. **Signal processing in JavaScript.** The mel spectrogram, windowing, mel inversion (NNLS) and Griffin-Lim are ported from the Python code to `site/js/vae/dsp.js`.
3. **Parity checks.** `scripts/parity/` compares the JavaScript and the PyTorch results on the same clip: mel error 7e-4, transfer error 4e-5 on a 29 s clip, and ONNX vs PyTorch below 1e-4. So the browser runs *the same model* we evaluated.
4. **A Web Worker** runs the model, so the page stays responsive. A 30 s clip takes about 1 s to analyse and 5–14 s to render (24 or 64 Griffin-Lim iterations).
5. **Explainability on the page.** While it works, the Studio shows what the VAE's style encoder hears (its genre probabilities) and where the clip sits in the style space, with the arrow of the transfer: `z_s' = (1 − s)·z_s + s·target`.

## The Studio interaction

- **One wheel.** The outer ring picks the target genre and the inner ring picks the strength (Subtle, Balanced or Bold, which is the VAE's style mix). The centre switches between the original and the styled version **at the same playback position**, so you hear the same moment in both.
- **Choosing ACE-Step or MusicGen** turns the wheel into a player for the team's examples:
  - upload is disabled, because these models do not run on the site;
  - the strength ring is dimmed, because there is one example per direction;
  - turning the wheel to a genre plays that model's example, and the clip's own genre plays the original.
- **The takes list** also offers a **real clip of the target genre**, as a reference for what the genre sounds like.
- **Downloads** are named after the model and the genre (`…_mindscape-<model>-<genre>.wav`), so an output is never mistaken for an original.

## One source of truth

`site/js/config.js` holds the genres, colours, strength presets and models. `docs/engineering/CONSTITUTION.md` holds the shared vocabulary and the honesty rules for the site:
- every number on a page comes from a stored result (`model/README.md`, `orchestra/work/test.json`);
- the privacy text must stay true.

## Quality and deployment

- **Consistency check** (`scripts/check_site.py`). It verifies that:
  - every file the page or the manifest points to exists;
  - every URL is relative (the site lives under `/Mindscape-genre-transfer/`);
  - every examples model has an example for every direction;
  - no WAV or file over 100 MB is published.
- **Continuous integration.** `site-check.yml` runs the check and `node --check` on every pull request.
- **Deployment.** `pages.yml` publishes `site/` **only when a pull request into `prod` is merged**. It stamps every `?v=dev` with the commit id, so returning visitors never mix new HTML with old cached CSS or JavaScript.
- **Browser tests.** A headless-Chrome script checked:
  - the Studio (demo clip, upload, VAE run, the ACE-Step, MusicGen and Orchestra GPT examples, the reference clip);
  - every page at 1440 px and 390 px (phone), with no horizontal overflow and 0 console errors.
- **Accessibility:**
  - keyboard control of the wheel and the model cards;
  - Space plays or pauses;
  - text labels on every chart;
  - reduced-motion support;
  - model colours checked for colour-vision deficiency.

## What we tried and dropped

- **Live ACE-Step and MusicGen.** We first connected the site to public Hugging Face Spaces and to a team GPU server (FastAPI, `server/`, still in the repository as an experiment tool). The free Spaces have small daily GPU quotas and the base ACE-Step Space has no LoRA, so visitors would not hear our fine-tuned model. A GPU server costs money and must be kept online. For a static, always-available site, the team's own renders are more honest and more reliable.
- **A MIDI arranging pipeline** that came with an earlier version of the site. It was not one of the team's models, so we removed it.
