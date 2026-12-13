# The Mindscape app

The website runs the VAE in the browser and plays the team's examples for the other three models. The **Mindscape
app** runs all four models for real, on your own NVIDIA GPU, on any clip you upload:

| Model | In the app |
|---|---|
| VAE | PyTorch from its checkpoint, [`site/models/vae/best.pt`](../site/models/vae/best.pt) (the same weights as the site's ONNX files), with the BigVGAN v2 vocoder (Griffin-Lim if it is missing). The browser only has Griffin-Lim, so the app's VAE sounds cleaner |
| ACE-Step 1.5 | the Cover task; the base turbo model until the team's LoRA adapters are added (see below) |
| MusicGen-Melody | `facebook/musicgen-melody` (weights CC BY-NC 4.0: non-commercial use only) |
| Orchestra GPT | the pipeline in [`orchestra/`](../orchestra/) with [`site/models/orchestra/model.pt`](../site/models/orchestra/model.pt); only toward classical |

It is the model server in [`server/`](../server/), which also serves the site, so the app is one address:
**http://localhost:8000/**. The server only listens to this computer, and a clip is deleted after its result is
fetched (or after 15 minutes).

## Windows (10 or 11, NVIDIA GPU with 8 GB or more)

1. Download the repository ([zip of `prod`](https://github.com/DVelascoHerruzo/Mindscape-genre-transfer/archive/refs/heads/prod.zip)) and unzip it.
2. Double-click **`Mindscape - Install.bat`**, once ([`install.ps1`](install.ps1)). It needs about 30 GB and puts
   everything in `%LOCALAPPDATA%\Mindscape`:
   - ACE-Step 1.5 and its Python environment, which also runs the server;
   - the Orchestra GPT's environment (Demucs, Basic Pitch with onnxruntime, pretty_midi), FluidSynth 2.6.4 and the GPT's `model.pt`;
   - MusicGen-Melody (about 6 GB). ACE-Step's checkpoints download on the first start;
   - BigVGAN v2, the VAE's vocoder (489 MB, checksum-checked; `-SkipBigVGAN` leaves the VAE on Griffin-Lim).

   Already installed? Run it again: finished steps are skipped and only BigVGAN is downloaded. Then restart the app.
3. Double-click **`Mindscape - Start.bat`** ([`start.ps1`](start.ps1)). The app opens in the browser while the models
   load. The **GPU** button at the top shows which models are ready. Close the window to stop it.

On GPUs under 14 GB the app keeps only the model in use on the GPU ([`server/presets.lowvram.yaml`](../server/presets.lowvram.yaml)).

You can also use the app from the published site: open **Get the app** → **Connect to the app**. Chrome asks once
to let the page reach this device.

**Times measured on an RTX 3080 (10 GB)**, for a 29 s demo clip:

| Model | Time |
|---|---|
| VAE (BigVGAN) | 1.7 s (4.4 s for the first job, while BigVGAN loads) |
| ACE-Step (base model) | 10–15 s |
| Orchestra GPT | 24–38 s |
| MusicGen-Melody | 51–54 s |

## The team's LoRA adapters

ACE-Step uses the LoRA adapters when their folders are listed in a YAML file passed as `MINDSCAPE_PRESETS`. Example:

```yaml
ace-step-lora:
  lora:
    paths: { classical: D:/lora/classical, jazz: D:/lora/jazz, metal: D:/lora/metal, pop: D:/lora/pop }
```

Until then the app says *base model, no LoRA* next to every ACE-Step take.

## Mac and Linux

There is no installer, but the pieces are the same:
- ACE-Step 1.5's environment (`uv sync` in its checkout) with `pip install -r server/requirements.txt`;
- an orchestra environment (`orchestra/environment.yml`), with `fluidsynth` on PATH.

Then, from the repository root:

```bash
ACESTEP_ROOT=… ORCHESTRA_PYTHON=…/bin/python ORCHESTRA_HOME=… python -m uvicorn server.app:app --host 127.0.0.1 --port 8000
```

Open http://localhost:8000/. Without a CUDA GPU the VAE and the Orchestra GPT still work; ACE-Step and MusicGen are very slow.

## What was tested

On 2026-12-13, on Windows 11 with an RTX 3080:
- `install.ps1` ran end to end into `%LOCALAPPDATA%\Mindscape` (about 30 GB, before the BigVGAN step was added), and
  `Mindscape - Start.bat` loaded all four models on CUDA. The BigVGAN step was then tested on its own (download,
  checksums, skip on a second run), and the VAE ran with it through `/jobs`.
- `start.ps1` also started the app from environments set up by hand, and all four models loaded on CUDA.
- From the Studio (headless Chrome), one uploaded clip went through every model. Each take was labelled and
  playable, with 0 console errors.
- The published-site route worked too: Connect, then disconnect.


## Installing the site only

**Get the app** → **Install Mindscape** installs the website as an app (`manifest.webmanifest` + `sw.js`). It opens in
its own window. Once the VAE has run once, it transforms your own clips offline too. This part needs no GPU and no download.
