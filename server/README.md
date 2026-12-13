# Mindscape model server

A small FastAPI server that runs **ACE-Step 1.5 + LoRA** and **MusicGen-Melody** (both need a GPU),
plus the **VAE** (CPU is fine). It is the team's experiment tool for rendering takes on a GPU.

> **The published site does not use it.** The site runs the VAE in the browser and plays the
> examples the team rendered with ACE-Step + LoRA and MusicGen. The connect button and `?server=`
> links described below belong to an earlier version of the site; to use the server today, call
> its API directly (§ API).

The contract (ids, presets, API) is in [`docs/engineering/CONSTITUTION.md`](../docs/engineering/CONSTITUTION.md) §3–4.
Genres, presets and the strength → parameter mapping are read from [`site/js/config.js`](../site/js/config.js),
so the site and the server cannot drift apart. Server-only settings live in [`presets.yaml`](presets.yaml).

## Run it on Colab (the usual way)

Open [`colab/Mindscape_model_server.ipynb`](colab/Mindscape_model_server.ipynb) in Colab with a
T4 GPU and run the cells in order. The notebook:

1. clones this repository;
2. copies `best.pt` (the VAE checkpoint) and the LoRA adapters from your Drive;
3. optionally installs ACE-Step 1.5;
4. starts the server with a random access key;
5. opens a Cloudflare quick tunnel and prints a link like
   `https://dvelascoherruzo.github.io/Mindscape-genre-transfer/?server=<tunnel>#key=<key>`.

That link opens the site already connected. The key travels in the URL fragment, which the
browser never sends to GitHub; the site stores it in `localStorage`.

## Run it locally

```bash
# from the repository root, Python 3.10+, ffmpeg on PATH (or pip install imageio-ffmpeg)
pip install -r server/requirements.txt
python -m uvicorn server.app:app --port 8000
```

Then open the site with `?server=http://localhost:8000` (or click **Models** → *Own GPU server*
and enter `http://localhost:8000`).

### On this computer's NVIDIA GPU (Windows), with all three models

ACE-Step 1.5 brings its own CUDA environment, so the server runs with that environment's Python:

```powershell
git clone https://github.com/ACE-Music/ACE-Step-1.5 C:\musicst\ACE-Step-1.5   # outside OneDrive
cd C:\musicst\ACE-Step-1.5; uv sync                                          # torch 2.7.1 + CUDA 12.8 (add --system-certs behind a TLS-inspecting proxy)
uv pip install --python C:\musicst\ACE-Step-1.5\.venv\Scripts\python.exe -r <repo>\server\requirements.txt
powershell -ExecutionPolicy Bypass -File <repo>\server\start_local.ps1          # server + the site, connected
```

`start_local.ps1` listens on 127.0.0.1 only (no other computer can reach it), keeps model
downloads in `C:\musicst\hf`, and opens the live site with `?server=http://localhost:8000`, which
switches ACE-Step and MusicGen to this server (on a site deployed before 2026-12-11, open the
Models chip instead, choose GPU server and connect to `http://localhost:8000`). Chrome may ask to let the site reach "apps on this
device": allow it. The first start downloads the models (MusicGen-Melody ≈ 6 GB, ACE-Step 1.5 turbo
several GB). Without a GPU, test the plumbing with the mock backends: they return an EQ'd copy of
the input.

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
| `MINDSCAPE_VAE_CKPT` | the VAE checkpoint (default `model/runs/demo/best.pt`) |
| `ACESTEP_ROOT` | the ACE-Step 1.5 checkout (default `presets.yaml` → `project_root`) |

### Models

| id | Backend | Needs | Strength preset → parameter |
|---|---|---|---|
| `vae` | `backends/vae.py`, reuses `model/vae` | `best.pt`; BigVGAN if downloaded (`python -m vae.vocoder --download` in `model/`), else Griffin-Lim | `style_mix` 0.4 / 0.7 / 1.0 |
| `musicgen` | `backends/musicgen.py`, transformers `MusicgenMelodyForConditionalGeneration` | GPU recommended; weights CC BY-NC 4.0 | `guidance_scale` 2.0 / 3.0 / 4.5 |
| `ace-step-lora` | `backends/acestep.py`, ACE-Step 1.5 *Cover* task | CUDA GPU, an ACE-Step 1.5 checkout, PEFT LoRA folders | `audio_cover_strength` 0.6 / 0.4 / 0.2 and `cover_noise_strength` 0.4 / 0.3 / 0.2 (presets.yaml) |

ACE-Step and MusicGen get a caption for the target genre from `site/js/config.js` → `captions`
(the same captions the site sends to the Hugging Face Spaces); a `captions:` map in `presets.yaml`
overrides them on the server only. A prompt typed on the site is appended to it.

The site can also run ACE-Step and MusicGen without this server, on their public Hugging Face
Spaces (docs/engineering/CONSTITUTION.md §4.3). Use this server when you need what the Spaces can't do: the
team's LoRA, MusicGen's strength presets, longer MusicGen output, or no daily quota.

> **Tested on an RTX 3080 (10 GB), Windows, 2026-12-11** (`start_local.ps1`, which picks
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
