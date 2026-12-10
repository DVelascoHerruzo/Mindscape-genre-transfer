# Mindscape model server

A small FastAPI server that runs the models the static site cannot run: **ACE-Step 1.5 + LoRA**
and **MusicGen-Melody** (both need a GPU), plus the **VAE** (CPU is fine). The site on GitHub Pages
connects to it from the **GPU server** button. Without a server, the site still runs the VAE and
the MIDI baseline in the browser and plays the pre-rendered gallery.

The contract (ids, presets, API) is in [`docs/CONSTITUTION.md`](../docs/CONSTITUTION.md) §3–4.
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

Then click **GPU server** on the site (a local copy, `python -m http.server` in `site/`, or the
Pages site) and enter `http://localhost:8000`. Without a GPU, test the plumbing with the mock
backends: they return an EQ'd copy of the input.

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
| `ace-step-lora` | `backends/acestep.py`, ACE-Step 1.5 *Cover* task | CUDA GPU, an ACE-Step 1.5 checkout, PEFT LoRA folders | `audio_cover_strength` 0.6 / 0.4 / 0.2 |

ACE-Step and MusicGen get a caption for the target genre from `site/js/config.js` → `captions`
(the same captions the site sends to the Hugging Face Spaces); a `captions:` map in `presets.yaml`
overrides them on the server only. A prompt typed on the site is appended to it.

The site can also run ACE-Step and MusicGen without this server, on their public Hugging Face
Spaces (docs/CONSTITUTION.md §4.3). Use this server when you need what the Spaces can't do: the
team's LoRA, MusicGen's strength presets, longer MusicGen output, or no daily quota.

> **Not yet tested on a GPU.** The ACE-Step and MusicGen backends follow the libraries'
> documented APIs (ACE-Step 1.5 `docs/en/INFERENCE.md`; transformers MusicGen-Melody). Locally,
> only the VAE and the mock backends were exercised end to end. Run the Colab notebook to test the
> GPU backends, and record the settings you evaluate.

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
