# Mindscape model server

A small FastAPI server that runs **ACE-Step 1.5 + LoRA** and **MusicGen-Melody** (both need a GPU),
the **VAE** (CPU is fine) and the **Orchestra GPT** (its pipeline runs in its own environment).

It is the engine of the **Mindscape app** ([`app/README.md`](../app/README.md)): it also serves the site, so
`http://localhost:8000/` is the whole app, and the Studio runs every model it has ready on the visitor's GPU.
On Windows, `Mindscape - Install.bat` and `Mindscape - Start.bat` set it up and start it. The published site
works without it (the VAE in the browser, the team's examples for the rest) and connects to it only when the
visitor presses **Get the app → Connect to the app**.

The contract (ids, presets, API) is in [`docs/engineering/CONSTITUTION.md`](../docs/engineering/CONSTITUTION.md) §3–4.
Genres, presets and the strength → parameter mapping are read from [`site/js/config.js`](../site/js/config.js),
so the site and the server cannot drift apart. Server-only settings live in [`presets.yaml`](presets.yaml).

## Run it on Colab (the team's rendering tool)

Open [`colab/Mindscape_model_server.ipynb`](colab/Mindscape_model_server.ipynb) in Colab with a
T4 GPU and run the cells in order. The notebook:

1. clones this repository;
2. copies `best.pt` (the VAE checkpoint) and the LoRA adapters from your Drive;
3. optionally installs ACE-Step 1.5;
4. starts the server with a random access key;
5. opens a Cloudflare quick tunnel and prints its address and the key.

Call that address with the API below (header `X-Mindscape-Key`). The notebook's printed site link
(`?server=…#key=…`) belongs to an earlier version of the site: today the site only connects to a server on
the visitor's own computer (the Mindscape app). The notebook also predates the Orchestra GPT backend.

## Run it locally

```bash
# from the repository root, Python 3.10+, ffmpeg on PATH (or pip install imageio-ffmpeg)
pip install -r server/requirements.txt
python -m uvicorn server.app:app --port 8000
```

Then open http://localhost:8000/ (the server serves `site/` too; `MINDSCAPE_SITE=0` turns that off).

### On this computer's NVIDIA GPU (Windows), with all four models

Use the Mindscape app: [`app/README.md`](../app/README.md) (`Mindscape - Install.bat` once, then
`Mindscape - Start.bat`). It runs this server with ACE-Step 1.5's environment, the orchestra environment and
FluidSynth, on 127.0.0.1 only, keeps model downloads in `%LOCALAPPDATA%\Mindscape\hf`, and opens
http://localhost:8000/. 2026-12-13, RTX 3080: all four models ready on CUDA; a 29 s clip took 0.5–1.2 s (VAE),
10–15 s (ACE-Step, no LoRA), 24–38 s (Orchestra GPT) and 51–54 s (MusicGen).

Without a GPU, test the plumbing with the mock backends: they return an EQ'd copy of the input.

```bash
MINDSCAPE_MOCK=musicgen,ace-step-lora python -m uvicorn server.app:app --port 8000
```

### Settings (environment variables)

| Variable | Meaning |
|---|---|
| `MINDSCAPE_MODELS` | backends to load (default `vae,musicgen,ace-step-lora`) |
| `MINDSCAPE_MOCK` | backends to replace by the mock, e.g. `musicgen,ace-step-lora` |
| `MINDSCAPE_KEY` | if set, every request except `/health` needs the header `X-Mindscape-Key` |
| `MINDSCAPE_ORIGINS` | extra allowed browser origins, comma-separated (GitHub Pages and localhost are always allowed) |
| `MINDSCAPE_PRESETS` | a YAML file merged over `presets.yaml`, e.g. LoRA paths on Colab |
| `MINDSCAPE_VAE_CKPT` | the VAE checkpoint (default `model/runs/demo/best.pt`, else the published `site/models/vae/best.pt`) |
| `ORCHESTRA_PYTHON`, `ORCHESTRA_HOME` | the Orchestra GPT's environment and a folder whose `work/` holds `model.pt` (copied from `site/models/orchestra/` if missing); FluidSynth on PATH |
| `MINDSCAPE_SITE` | `0` = don't serve `site/` at `/` |
| `ACESTEP_ROOT` | the ACE-Step 1.5 checkout (default `presets.yaml` → `project_root`) |

### Models

| id | Backend | Needs | Strength preset → parameter |
|---|---|---|---|
| `vae` | `backends/vae.py`, reuses `model/vae` | `best.pt`; BigVGAN if downloaded (`python -m vae.vocoder --download` in `model/`), else Griffin-Lim | `style_mix` 0.4 / 0.7 / 1.0 |
| `musicgen` | `backends/musicgen.py`, transformers `MusicgenMelodyForConditionalGeneration` | GPU recommended; weights CC BY-NC 4.0 | `guidance_scale` 2.0 / 3.0 / 4.5 |
| `ace-step-lora` | `backends/acestep.py`, ACE-Step 1.5 *Cover* task | CUDA GPU, an ACE-Step 1.5 checkout, PEFT LoRA folders | `audio_cover_strength` 0.6 / 0.4 / 0.2 and `cover_noise_strength` 0.4 / 0.3 / 0.2 (presets.yaml) |
| `orchestra-gpt` | `backends/orchestra.py` → `orchestra_worker.py` in the orchestra environment: Demucs + Basic Pitch, the GPT, FluidSynth | `model.pt`, FluidSynth; classical only | none (the strength does not apply) |

ACE-Step and MusicGen get a caption for the target genre from `site/js/config.js` → `captions`
(the same captions the site sends to the Hugging Face Spaces); a `captions:` map in `presets.yaml`
overrides them on the server only. A prompt typed on the site is appended to it.


> **Tested on an RTX 3080 (10 GB), Windows, 2026-12-11** (with the launcher that `app/start.ps1` replaced; it picks
> `presets.lowvram.yaml` below 14 GB). All three models load on CUDA; idle VRAM ≈ 1.1 GB.
>
> | Model | Time for a 30 s clip | Chroma vs source (1 clip) |
> |---|---|---|
> | `vae` | 1–3 s | 0.66 |
> | `musicgen` (melody, fp16) | ≈ 52 s | 0.52 |
> | `ace-step-lora` (turbo, **no LoRA**) | 8–16 s | 0.28–0.61 by preset (mean of 4 directions) |
>
> ACE-Step needed `cover_noise_strength` (see presets.yaml for the sweep); MusicGen needed a fix
> for transformers 4.57, which dropped the melody and text conditioning
> (`keep_conditioning_on_first_step` in backends/musicgen.py). Not tested here: the LoRA path (no
> adapter on this machine) and the Colab notebook.

## API

| Method | Path | |
|---|---|---|
| `GET` | `/health` | `{ok, version, genres, models: {id: {ready, device, detail, reason}}, limits, auth, queue}`; no key needed |
| `POST` | `/jobs` | multipart: `file`, `model`, `target`, `preset` (or `strength` 0–1), optional `prompt` (≤ 300 chars), `seed` → `202 {id}` |
| `GET` | `/jobs/{id}` | `{status: queued|running|done|error, stage, progress, position, error, params, seconds}` |
| `GET` | `/jobs/{id}/audio` | the WAV; the job and its files are deleted once it has been sent |

Limits: 30 s of audio (longer uploads are cut), 20 MB per upload, one job at a time on the GPU.
Inputs and outputs are deleted after the result is fetched, or after 15 minutes.

CORS allows `https://dvelascoherruzo.github.io` and any `localhost` / `127.0.0.1` port, and answers
Chrome's Private Network Access preflight, so the Pages site can also reach a server on your own machine.

## Privacy

A clip sent to this server leaves the user's device. The site says so before every server run, and
the VAE and the MIDI baseline never upload anything. Share a tunnel link only with your team, and
stop the server (last notebook cell) when you are done.
