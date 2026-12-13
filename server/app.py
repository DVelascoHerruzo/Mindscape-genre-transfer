"""Mindscape model server: runs the GPU models for the static website (docs/engineering/CONSTITUTION.md §4.2).

    uvicorn server.app:app --host 0.0.0.0 --port 8000          # from the repository root

Environment
  MINDSCAPE_MODELS    backends to load, default "vae,musicgen,ace-step-lora"
  MINDSCAPE_MOCK      backends to replace by the mock (an EQ'd copy), e.g. "musicgen,ace-step-lora"
  MINDSCAPE_KEY       if set, every request except /health needs the header X-Mindscape-Key
  MINDSCAPE_ORIGINS   extra allowed browser origins, comma-separated
  MINDSCAPE_PRESETS   a YAML file merged over server/presets.yaml (e.g. LoRA paths on Colab)
  MINDSCAPE_VAE_CKPT  the VAE checkpoint (default model/runs/demo/best.pt, else site/models/vae/best.pt)
  ACESTEP_ROOT        the ACE-Step 1.5 checkout
  ORCHESTRA_PYTHON    the orchestra environment's python; ORCHESTRA_HOME: its folder (see backends/orchestra.py)
  MINDSCAPE_SITE      "0" to stop serving site/ at / (by default the server is also the Mindscape app's web server)

app/start.ps1 sets all of these for the Mindscape app (Windows); app/README.md explains it.
"""

import inspect
import json
import os
import queue
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import traceback
from pathlib import Path

try:  # use the operating system's certificate store for model downloads (needed behind TLS-inspecting networks)
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass

import yaml
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask

from .backends.base import ffmpeg

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1"
JOB_TTL = 15 * 60


def load_config():
    """site/js/config.js is strict JSON after `window.MS_CONFIG =` (one source of truth for site and server)."""
    text = (ROOT / "site/js/config.js").read_text(encoding="utf-8")
    start = re.search(r"^window\.MS_CONFIG\s*=", text, re.M)  # at a line start, not in the comment
    return json.loads(text[start.end():].strip().rstrip(";"))


def merge(base, extra):
    for k, v in (extra or {}).items():
        base[k] = merge(base.get(k) or {}, v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return base


def load_presets():
    presets = yaml.safe_load((Path(__file__).with_name("presets.yaml")).read_text(encoding="utf-8"))
    extra = os.environ.get("MINDSCAPE_PRESETS")
    if extra:
        merge(presets, yaml.safe_load(Path(extra).read_text(encoding="utf-8")))
    return presets


CONFIG = load_config()
PRESETS = load_presets()
GENRES = [g["id"] for g in CONFIG["genres"]]
PRESET_IDS = [p["id"] for p in CONFIG["presets"]]
LIMITS = CONFIG["limits"]
KEY = os.environ.get("MINDSCAPE_KEY") or None
WORK = Path(tempfile.mkdtemp(prefix="mindscape_"))


def make_backend(model_id):
    from .backends.mock import MockBackend

    mocks = {m.strip() for m in os.environ.get("MINDSCAPE_MOCK", "").split(",") if m.strip()}
    settings = dict(PRESETS.get(model_id) or {})
    settings.setdefault("captions", PRESETS.get("captions") or CONFIG.get("captions", {}))
    settings.setdefault("seconds", PRESETS.get("seconds", 30))
    if model_id in mocks:
        return MockBackend(model_id, settings, CONFIG)
    if model_id == "vae":
        from .backends.vae import VAEBackend
        return VAEBackend(settings, CONFIG)
    if model_id == "musicgen":
        from .backends.musicgen import MusicGenBackend
        return MusicGenBackend(settings, CONFIG)
    if model_id == "ace-step-lora":
        from .backends.acestep import AceStepBackend
        return AceStepBackend(settings, CONFIG)
    if model_id == "orchestra-gpt":
        from .backends.orchestra import OrchestraBackend
        return OrchestraBackend(settings, CONFIG)
    raise ValueError(f"unknown model {model_id!r}")


SERVER_MODELS = [m["id"] for m in CONFIG["methods"] if "server" in m["runs"]]
WANTED = [m.strip() for m in os.environ.get("MINDSCAPE_MODELS", ",".join(SERVER_MODELS)).split(",") if m.strip()]
BACKENDS = {m: make_backend(m) for m in WANTED if m in SERVER_MODELS}
TARGETS = {m["id"]: m.get("targets") or GENRES for m in CONFIG["methods"]}
GPU = {"name": None}


def find_gpu():
    try:
        import torch

        if torch.cuda.is_available():
            GPU["name"] = torch.cuda.get_device_name(0)
            GPU["gb"] = round(torch.cuda.get_device_properties(0).total_memory / 2**30, 1)
    except Exception:  # no torch or no driver: the page says "CPU"
        pass


def load_all():
    for backend in BACKENDS.values():
        backend.reason = "loading…"
        try:
            backend.load()
        except Exception as err:  # keep the server up; /health explains
            backend.ready = False
            backend.reason = f"failed to load: {err}"
            traceback.print_exc()


# Jobs -----------------------------------------------------------------------------------------
JOBS = {}
PENDING = []
LOCK = threading.Lock()
TASKS = queue.Queue()


def public(job):
    out = {k: job[k] for k in ("id", "status", "stage", "progress", "params") if k in job}
    for k in ("error", "seconds", "detail"):
        if job.get(k) is not None:
            out[k] = job[k]
    if job["status"] == "queued":
        with LOCK:
            out["position"] = PENDING.index(job["id"]) + 1 if job["id"] in PENDING else 0
    return out


def worker():
    while True:
        job_id = TASKS.get()
        with LOCK:
            if job_id in PENDING:
                PENDING.remove(job_id)
            job = JOBS.get(job_id)
        if not job:
            continue
        job.update(status="running", stage="Starting", progress=0.0)
        started = time.time()

        def progress(stage, fraction):
            job["stage"], job["progress"] = stage, max(0.0, min(1.0, float(fraction)))

        p = job["params"]
        backend = BACKENDS[p["model"]]
        backend.detail_last = None  # what this job used (e.g. the LoRA adapter), if the backend reports it
        try:
            out = backend.transform(job["input"], job["dir"], p["target"], p["strength"], p["preset"],
                                    p.get("prompt"), p.get("seed"), progress)
            job.update(output=Path(out), status="done", stage="Done", progress=1.0, seconds=round(time.time() - started, 1),
                       detail=backend.detail_last)
        except Exception as err:
            traceback.print_exc()
            job.update(status="error", error=str(err) or err.__class__.__name__, stage="Failed")
            shutil.rmtree(job["dir"], ignore_errors=True)


def janitor():
    while True:
        time.sleep(60)
        now = time.time()
        with LOCK:
            old = [j for j in JOBS.values() if now - j["created"] > JOB_TTL and j["status"] != "running"]
            for job in old:
                JOBS.pop(job["id"], None)
                if job["id"] in PENDING:
                    PENDING.remove(job["id"])
        for job in old:
            shutil.rmtree(job["dir"], ignore_errors=True)


# App ------------------------------------------------------------------------------------------
app = FastAPI(title="Mindscape model server", version=VERSION)

origins = ["https://dvelascoherruzo.github.io"] + [o.strip() for o in os.environ.get("MINDSCAPE_ORIGINS", "").split(",") if o.strip()]
cors = dict(
    allow_origins=origins,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["X-Mindscape-Key", "Content-Type"],
    max_age=600,
)
NATIVE_PNA = "allow_private_network" in inspect.signature(CORSMiddleware.__init__).parameters
if NATIVE_PNA:  # recent Starlette answers Private-Network-Access preflights itself
    cors["allow_private_network"] = True
app.add_middleware(CORSMiddleware, **cors)


class PrivateNetworkAccess:
    """Chrome asks before a public page (GitHub Pages) calls a local server; answer yes (older Starlette)."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.inner(scope, receive, send)
        asks = any(k == b"access-control-request-private-network" for k, _ in scope.get("headers", []))

        async def patched(message):
            if asks and message["type"] == "http.response.start":
                message.setdefault("headers", []).append((b"access-control-allow-private-network", b"true"))
            await send(message)

        return await self.inner(scope, receive, patched)


if not NATIVE_PNA:
    app.add_middleware(PrivateNetworkAccess)


def check_key(x_mindscape_key: str = Header(default=None)):
    if KEY and not (x_mindscape_key and secrets.compare_digest(x_mindscape_key, KEY)):
        raise HTTPException(401, "missing or wrong X-Mindscape-Key")


@app.on_event("startup")
def startup():
    find_gpu()
    threading.Thread(target=load_all, daemon=True).start()
    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=janitor, daemon=True).start()


@app.get("/health")
def health():
    return {
        "ok": True,
        "app": "mindscape",
        "version": VERSION,
        "gpu": GPU,
        "genres": GENRES,
        "models": {m: b.status() for m, b in BACKENDS.items()},
        "limits": LIMITS,
        "auth": bool(KEY),
        "queue": len(PENDING),
    }


@app.post("/jobs", status_code=202, dependencies=[Depends(check_key)])
async def create_job(file: UploadFile = File(...), model: str = Form(...), target: str = Form(...),
                     preset: str = Form(None), strength: float = Form(None), prompt: str = Form(None),
                     seed: int = Form(None)):
    backend = BACKENDS.get(model)
    if not backend:
        raise HTTPException(400, f"model {model!r} is not served here; available: {list(BACKENDS)}")
    if not backend.ready:
        raise HTTPException(503, f"{model} is not ready: {backend.reason}")
    if target not in GENRES:
        raise HTTPException(400, f"target must be one of {GENRES}")
    if target not in TARGETS.get(model, GENRES):
        raise HTTPException(400, f"{model} only goes to {', '.join(TARGETS[model])}")
    if preset is not None and preset not in PRESET_IDS:
        raise HTTPException(400, f"preset must be one of {PRESET_IDS}")
    if preset is None and (strength is None or not 0 <= strength <= 1):
        raise HTTPException(400, "give a preset or a strength between 0 and 1")
    if preset is not None:
        strength = next(p["strength"] for p in CONFIG["presets"] if p["id"] == preset)
    if prompt and len(prompt) > 300:
        raise HTTPException(400, "prompt is limited to 300 characters")

    job_id = secrets.token_urlsafe(9)
    job_dir = WORK / job_id
    job_dir.mkdir()
    raw = job_dir / ("upload" + re.sub(r"[^.\w]", "", Path(file.filename or "").suffix)[:8])
    size, limit = 0, LIMITS["max_mb"] * 1024 * 1024
    with open(raw, "wb") as out:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > limit:
                shutil.rmtree(job_dir, ignore_errors=True)
                raise HTTPException(413, f"uploads are limited to {LIMITS['max_mb']} MB")
            out.write(chunk)
    source = job_dir / "input.wav"
    done = subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(raw), "-t", str(LIMITS["max_seconds"]),
                           "-ar", "48000", str(source)], capture_output=True)
    raw.unlink(missing_ok=True)
    if done.returncode != 0:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(400, "could not decode the upload; try MP3 or WAV")

    params = {"model": model, "target": target, "preset": preset, "strength": strength,
              "prompt": prompt or None, "seed": seed}
    job = {"id": job_id, "status": "queued", "stage": "Queued", "progress": 0.0, "params": params,
           "created": time.time(), "dir": job_dir, "input": source}
    with LOCK:
        JOBS[job_id] = job
        PENDING.append(job_id)
    TASKS.put(job_id)
    return {"id": job_id}


@app.get("/jobs/{job_id}", dependencies=[Depends(check_key)])
def get_job(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "unknown or expired job")
    return public(job)


@app.get("/jobs/{job_id}/audio", dependencies=[Depends(check_key)])
def get_audio(job_id: str):
    job = JOBS.get(job_id)
    if not job or job["status"] != "done":
        raise HTTPException(404, "no audio for this job (unknown, expired or not finished)")

    def forget():
        with LOCK:
            JOBS.pop(job_id, None)
        shutil.rmtree(job["dir"], ignore_errors=True)

    name = f"mindscape-{job['params']['model']}-{job['params']['target']}.wav"
    return FileResponse(job["output"], media_type="audio/wav", filename=name, background=BackgroundTask(forget))


# The site itself, so the Mindscape app is one address (http://localhost:8000/) with no cross-origin calls.
# Mounted last: the API routes above take precedence.
if os.environ.get("MINDSCAPE_SITE", "1") != "0":
    app.mount("/", StaticFiles(directory=ROOT / "site", html=True), name="site")
