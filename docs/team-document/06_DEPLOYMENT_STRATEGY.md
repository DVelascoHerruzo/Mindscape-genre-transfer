# Deployment strategy

## Principle: run each model where it is cheapest and still honest

Our four approaches differ by three orders of magnitude in size. So one deployment does not fit all:

| Approach | Size | Needs | Deployed as |
|---|---|---|---|
| **VAE** (ours) | 8.05 M parameters, 32 MB as ONNX | A CPU | **Live in the visitor's browser** on the public site |
| **Orchestra GPT** (ours) | 3.47 M parameters, plus pretrained Demucs and Basic Pitch | A laptop (Python, FluidSynth) | **A Python package with a command line** (`orchestra compose song.mp3`) and a notebook |
| **ACE-Step 1.5 + LoRA** | About 2 B parameters, plus the LoRA adapters | A GPU with about 10 GB | **Pre-rendered examples** on the site; rendered on a GPU by the team |
| **MusicGen-Melody** | About 1.5 B parameters | A GPU; non-commercial weights (CC BY-NC 4.0) | **Pre-rendered examples** on the site |

## What is deployed today

**1. A static website on GitHub Pages** ([`site/`](../../site/)).
- No server, so it costs nothing and is always online.
- The VAE runs **client-side**: ONNX Runtime Web (WebAssembly) in a Web Worker, with the signal processing ported to JavaScript and checked against PyTorch. The first visit downloads 32 MB; after that, a 30 s clip takes about 5–14 s to transform on a normal PC.
- **Privacy by design:** the visitor's audio never leaves the device.
- The ACE-Step + LoRA and MusicGen outputs are static MP3 files (4 demo clips × 3 target genres each), and so are the Orchestra GPT's (the demo clips → classical). Visitors can compare all four models on the same inputs. The orchestra examples are rendered offline with `scripts/build_orchestra_demo.py` (a GPU for Demucs, FluidSynth for the sound), which keeps the site static.

**2. Release process.**
- Work happens on branches and is merged into `dev`.
- A pull request from `dev` into `prod` triggers checks (`scripts/check_site.py`, JavaScript syntax).
- Merging into `prod` publishes the site.
- Each deploy stamps the files with the commit id, so browsers never mix old and new files.

**3. The orchestra GPT** is distributed as code:
- `pip install .` or the conda `environment.yml`;
- three reproducible steps: `orchestra data`, `orchestra train`, `orchestra evaluate`;
- the notebook shows every result.

The trained weights and the audio stay out of the public repository (copyright, file size) and are shared within the team.

## Why we did not serve the large models live

- **Cost and availability.** A GPU server costs money for every hour it is online. The free Hugging Face Spaces we tested have small daily GPU quotas per visitor.
- **Fidelity.** The public ACE-Step Space runs the base model without our LoRA, so visitors would not hear *our* fine-tuned model.
- **Licences.** MusicGen's weights are non-commercial. Serving them is fine for teaching, but not as a product.
- **Reproducibility.** Pre-rendered files are exactly what we evaluated and listened to.

The team built a small GPU model server ([`server/`](../../server/), FastAPI, one job at a time, Colab or local GPU) to render and test takes. It shows how live serving would work, but the public site does not depend on it.

## How we would deploy it as a product

1. **Keep the VAE on the device.** It is the cheapest and most private option, and it scales for free with the number of users. Next step: quantise the ONNX model (int8) to shrink the first download.
2. **Serve the large models behind a job queue on rented GPUs.**
   - A container per model: ACE-Step with the LoRA adapters loaded at start.
   - An API that accepts a 30 s clip, returns a job id and is polled for the result.
   - Autoscaling to zero when idle.
   - A cache keyed by (clip hash, model, genre, strength), so a repeated request costs nothing.
   - MusicGen would need commercially licensed weights first.
3. **Run the orchestra GPT as a batch job.** It takes about 1.5 minutes per song on a laptop, and Demucs dominates the time. A CPU worker is enough; a GPU only speeds up Demucs.
4. **Safeguards before opening it to the public:**
   - upload limits (duration, size);
   - delete uploads after each job;
   - an audio watermark on generated outputs;
   - outputs named as transformations;
   - a takedown process for copyrighted inputs.
5. **Monitoring:** job times, failure rate, GPU cost per output, and a small listening panel to check quality after each model update.
