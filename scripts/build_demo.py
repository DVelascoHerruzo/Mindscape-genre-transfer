"""Build the website's demo gallery and its metrics from the three audio models' outputs.
(The Orchestra GPT's examples are rendered by scripts/build_orchestra_demo.py; this script keeps them.)

    python scripts/build_demo.py --ace-step DIR --musicgen DIR [--checkpoint model/runs/demo/best.pt]

Inputs
  --ace-step / --musicgen   the folders exported from Drive: <source>_to_<target>/{source_<g>.wav,
                            reference_<g>.wav, transfer_<source>_<target>.wav} for 12 directions.
                            Both models were run on the same 4 source and 4 reference clips.
  --checkpoint              the VAE. It is run here on the same 4 sources x 3 targets (strength 1,
                            one real piece's style, Griffin-Lim: exactly what the browser does).

Outputs (in site/demo/)
  audio/<source>/source.mp3, audio/<source>/<model>_<target>.mp3, audio/references/<genre>.mp3
  manifest.json   the gallery: sources, references, outputs[model][target]
  metrics.json    per output: chroma (notes kept), CLAP P(target) (independent judge), the VAE's
                  own style classifier P(target) (not independent for the VAE), and their summary.

Needs ffmpeg (FFMPEG env var, PATH, or the imageio-ffmpeg package) and the CLAP model
(laion/clap-htsat-unfused, downloaded by transformers on first use; set HF_HOME to keep it
outside OneDrive).
"""

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))

from vae import audio  # noqa: E402
from vae.transfer import Bundle  # noqa: E402

GENRES = ("classical", "jazz", "metal", "pop")  # site order (docs/engineering/CONSTITUTION.md)
MODELS = ("vae", "ace-step-lora", "musicgen")
CLAP_ID = "laion/clap-htsat-unfused"
CLAP_LABELS = {"classical": "classical", "jazz": "jazz", "metal": "heavy metal", "pop": "pop"}
CLAP_TEMPLATES = ("{} music", "a recording of {} music", "this is a {} song")
MP3_KBPS = 128


def ffmpeg():
    exe = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if not exe:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
    return exe


def read(path, rate):
    raw = subprocess.run([ffmpeg(), "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(rate), "-"],
                         check=True, capture_output=True).stdout
    return torch.from_numpy(np.frombuffer(raw, dtype="<f4").copy())


def to_mp3(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(src), "-ac", "1", "-codec:a", "libmp3lame",
                    "-b:a", f"{MP3_KBPS}k", str(dst)], check=True)


def seconds(path):
    return round(len(read(path, 16000)) / 16000, 2)


def _features(out):
    """transformers < 5 returns a tensor, 5.x a model output with pooler_output."""
    return out if torch.is_tensor(out) else out.pooler_output


class Clap:
    """Zero-shot genre judge: mean CLAP embedding of 10 s chunks vs. prompt-ensembled genre texts."""

    def __init__(self):
        from transformers import ClapModel, ClapProcessor

        self.model = ClapModel.from_pretrained(CLAP_ID).eval()
        self.proc = ClapProcessor.from_pretrained(CLAP_ID)
        with torch.no_grad():
            texts = [t.format(CLAP_LABELS[g]) for g in GENRES for t in CLAP_TEMPLATES]
            emb = _features(self.model.get_text_features(**self.proc(text=texts, return_tensors="pt", padding=True)))
            emb = torch.nn.functional.normalize(emb, dim=-1).reshape(len(GENRES), len(CLAP_TEMPLATES), -1).mean(1)
            self.text = torch.nn.functional.normalize(emb, dim=-1)
            self.scale = float(self.model.logit_scale_a.exp())

    @torch.no_grad()
    def probs(self, path):
        wav = read(path, 48000).numpy()
        size = 480000  # exactly 10 s, so the processor never crops at random
        chunks = [wav[i: i + size] for i in range(0, max(1, len(wav) - size + 1), size)]
        chunks = [np.pad(c, (0, size - len(c))) for c in chunks]
        feats = self.proc(audio=chunks, sampling_rate=48000, return_tensors="pt")
        emb = torch.nn.functional.normalize(_features(self.model.get_audio_features(**feats)), dim=-1).mean(0)
        logits = self.scale * torch.nn.functional.normalize(emb, dim=-1) @ self.text.T
        return dict(zip(GENRES, logits.softmax(-1).tolist()))


@torch.no_grad()
def vae_classifier(bundle, path):
    """The VAE's own style classifier (style encoder + linear head), averaged over windows."""
    wav = audio.trim_and_level(read(path, audio.SAMPLE_RATE)[: audio.SAMPLE_RATE * 30])
    mel = audio.log_mel(wav)
    size, step = 256, 224
    starts = list(range(0, max(1, mel.shape[1] - size), step)) + [max(0, mel.shape[1] - size)]
    probs = []
    for s in starts:
        window = mel[:, s: s + size]
        if window.shape[1] < size:
            window = torch.nn.functional.pad(window[None], (0, size - window.shape[1]), mode="replicate")[0]
        x = ((window - bundle.mean[:, None]) / bundle.std[:, None])[None]
        style, _ = bundle.model.encode_style(x)
        probs.append(bundle.model.classifier(style).softmax(-1)[0])
    p = torch.stack(probs).mean(0).tolist()
    return dict(zip(bundle.genres, p))


def harmonic(a, b):
    return 0.0 if a <= 0 or b <= 0 else 2 * a * b / (a + b)


def find(folder, name):
    hits = list(Path(folder).glob(f"**/{name}"))
    if not hits:
        raise SystemExit(f"missing {name} in {folder}")
    return hits[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--ace-step", required=True)
    parser.add_argument("--musicgen", required=True)
    parser.add_argument("--checkpoint", default=str(ROOT / "model/runs/demo/best.pt"))
    parser.add_argument("--out", default=str(ROOT / "site/demo"))
    parser.add_argument("--work", default=None, help="scratch folder for WAVs (default: a temp dir)")
    args = parser.parse_args()

    out = Path(args.out)
    work = Path(args.work or (Path(os.environ.get("TEMP", "/tmp")) / "mindscape_demo"))
    work.mkdir(parents=True, exist_ok=True)
    meta = json.loads((ROOT / "site/models/vae/vae_meta.json").read_text())
    bundle = Bundle.load(args.checkpoint, "cpu")
    folders = {"ace-step-lora": Path(args.ace_step), "musicgen": Path(args.musicgen)}

    # 1. Collect the WAVs: sources, references, the two models' transfers.
    wavs = {"source": {}, "reference": {}, **{m: {} for m in MODELS}}
    for g in GENRES:
        other = next(t for t in GENRES if t != g)
        wavs["source"][g] = find(folders["ace-step-lora"], f"{g}_to_{other}/source_{g}.wav")
        wavs["reference"][g] = find(folders["ace-step-lora"], f"{other}_to_{g}/reference_{g}.wav")
        for model, folder in folders.items():
            for t in GENRES:
                if t != g:
                    wavs[model][(g, t)] = find(folder, f"{g}_to_{t}/transfer_{g}_{t}.wav")

    # 2. The VAE on the same sources: strength 1, the medoid training piece's style, Griffin-Lim.
    vae_seconds = []
    for g in GENRES:
        wav = audio.trim_and_level(audio.read_audio(wavs["source"][g], 30))
        mel = audio.log_mel(wav)
        wavs.setdefault("source_trimmed", {})[g] = path = work / f"source_{g}_trimmed.wav"
        audio.write_wav(path, wav)
        for t in GENRES:
            if t == g:
                continue
            t0 = time.perf_counter()
            example = meta["default_example"][bundle.genres.index(t)]
            styled = audio.mel_to_audio(bundle.transfer(mel, t, 1.0, example))
            vae_seconds.append(time.perf_counter() - t0)
            path = work / f"vae_{g}_{t}.wav"
            audio.write_wav(path, styled)
            wavs["vae"][(g, t)] = path
            print(f"vae {g} -> {t}: {vae_seconds[-1]:.1f} s")

    # 3. MP3s for the site.
    audio_dir = out / "audio"
    for stale in audio_dir.rglob("*.mp3"):  # files only: OneDrive can lock the folders themselves
        if not stale.name.startswith("orchestra-gpt_"):  # rendered by scripts/build_orchestra_demo.py
            stale.unlink()
    files = {"sources": {}, "references": {}}
    for g in GENRES:
        rel = f"demo/audio/{g}/source.mp3"
        to_mp3(wavs["source"][g], out.parent / rel)
        files["sources"][g] = rel
        rel = f"demo/audio/references/{g}.mp3"
        to_mp3(wavs["reference"][g], out.parent / rel)
        files["references"][g] = rel
    outputs = {g: {m: {} for m in MODELS} for g in GENRES}
    for m in MODELS:
        for (g, t), path in wavs[m].items():
            rel = f"demo/audio/{g}/{m}_{t}.mp3"
            to_mp3(path, out.parent / rel)
            outputs[g][m][t] = rel

    # 4. Metrics.
    clap = Clap()
    judged = {}  # path -> {"clap": {...}, "vae": {...}}

    def judge(path):
        key = str(path)
        if key not in judged:
            judged[key] = {"clap": clap.probs(path), "vae": vae_classifier(bundle, path)}
        return judged[key]

    real_hits = {"clap": 0, "vae": 0}
    for kind in ("source", "reference"):
        for g in GENRES:
            j = judge(wavs[kind][g])
            for name in real_hits:
                real_hits[name] += max(j[name], key=j[name].get) == g

    rows = []
    for g in GENRES:
        src = audio.read_audio(wavs["source"][g], 30)
        src_trim = audio.read_audio(wavs["source_trimmed"][g], 30)
        for t in GENRES:
            if t == g:
                continue
            candidates = [("source", wavs["source"][g]), ("reference", wavs["reference"][t])]
            candidates += [(m, wavs[m][(g, t)]) for m in MODELS]
            for model, path in candidates:
                j = judge(path)
                ref = src_trim if model == "vae" else src  # the VAE starts from the trimmed clip
                chroma = 1.0 if model == "source" else audio.chroma_similarity(audio.read_audio(path, 30), ref)
                rows.append({
                    "source": g, "target": t, "model": model,
                    "chroma": round(float(chroma), 4),
                    "clap_target": round(j["clap"][t], 4),
                    "vae_cls_target": round(j["vae"][t], 4),
                    "hm": round(harmonic(j["clap"][t], max(0.0, float(chroma))), 4),
                    "clap": {k: round(v, 4) for k, v in j["clap"].items()},
                })

    def mean(model, key):
        vals = [r[key] for r in rows if r["model"] == model]
        return round(float(np.mean(vals)), 4)

    summary = {m: {k: mean(m, k) for k in ("chroma", "clap_target", "vae_cls_target", "hm")}
               for m in ("source", "reference", *MODELS)}
    metrics = {
        "version": 1,
        "generated": datetime.date.today().isoformat(),
        "about": "Built by scripts/build_demo.py. 4 source clips x 3 targets per model; one clip per "
                 "direction, so treat differences as illustrative, not significant.",
        "judges": {
            "clap": {"model": CLAP_ID, "labels": CLAP_LABELS, "templates": list(CLAP_TEMPLATES),
                     "real_clip_accuracy": f"{real_hits['clap']}/8",
                     "note": "Zero-shot; independent of all three models."},
            "vae_cls": {"model": "the VAE's own style encoder + classifier",
                        "real_clip_accuracy": f"{real_hits['vae']}/8",
                        "note": "Trained on MIDI-synthesised audio and part of the VAE, so it is not an independent judge of the VAE."},
            "chroma": {"note": "vae.audio.chroma_similarity to the source: 1 = same notes over time, ~0.04 = unrelated pieces."},
            "hm": {"note": "Harmonic mean of CLAP P(target) and chroma, the same kind of rule as model/README.md's headline."},
        },
        "runtime": {
            "vae_python_cpu_seconds_per_clip": round(float(np.mean(vae_seconds)), 1),
            "note": "ACE-Step LoRA and MusicGen were run by the team on a GPU; their runtimes were not recorded with these files.",
        },
        "summary": summary,
        "rows": rows,
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=1))

    sources = []
    for g in GENRES:
        sources.append({
            "id": g, "genre": g,
            "title": f"{g.capitalize()} excerpt",
            "seconds": seconds(wavs["source"][g]),
            "audio": files["sources"][g],
            "outputs": outputs[g],
        })
    manifest = {
        "version": 2,
        "about": "Demo gallery for the Mindscape site. Built by scripts/build_demo.py; schema in docs/engineering/CONSTITUTION.md.",
        "credit": "Source and reference clips: GTZAN genre collection (G. Tzanetakis and P. Cook, 2002), "
                  "used for non-commercial research and teaching; rights remain with the original rights holders.",
        "settings": {
            "vae": {"strength": 1.0, "style": "one real training piece (the most typical of the genre)", "vocoder": "Griffin-Lim"},
            "ace-step-lora": {"note": "Rendered by the team (ACE-Step 1.5 + LoRA); settings not stored with the files."},
            "musicgen": {"note": "Rendered by the team (MusicGen, 32 kHz); settings not stored with the files."},
        },
        "references": files["references"],
        "sources": sources,
    }
    # The Orchestra GPT's examples come from scripts/build_orchestra_demo.py (another environment): keep them.
    old = json.loads((out / "manifest.json").read_text(encoding="utf-8")) if (out / "manifest.json").exists() else {}
    for s in old.get("sources", []):
        kept = (s.get("outputs") or {}).get("orchestra-gpt")
        new = next((x for x in sources if x["id"] == s["id"]), None)
        if kept and new and all((ROOT / "site" / rel).exists() for rel in kept.values()):
            new["outputs"]["orchestra-gpt"] = kept
    if "orchestra-gpt" in old.get("settings", {}):
        manifest["settings"]["orchestra-gpt"] = old["settings"]["orchestra-gpt"]
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    size = sum(p.stat().st_size for p in audio_dir.rglob("*.mp3")) / 1e6
    print(json.dumps({"summary": summary, "judges": {k: v.get("real_clip_accuracy") for k, v in metrics["judges"].items()},
                      "mp3_mb": round(size, 1)}, indent=1))


if __name__ == "__main__":
    main()
