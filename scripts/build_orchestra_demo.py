"""Render the Orchestra GPT's examples for the website's demo gallery and add them to the manifest.

    cd <a folder whose work/ holds model.pt>      # made by `orchestra data` + `orchestra train`; keep it outside OneDrive
    python <repo>/scripts/build_orchestra_demo.py [jazz metal pop]

Runs William's pipeline from orchestra/ unchanged (listen -> arrange -> to_midi -> FluidSynth) on each demo clip
(site/demo/audio/<source>/source.mp3), toward classical, the only direction the Orchestra GPT does. The classical clip
is skipped: it is already classical. Then, like scripts/build_demo.py does for the other models:
  * the start is padded with the clip's first beat, so the orchestra lines up with the source in the site's A/B,
    and the result is cut to the clip's length;
  * it is encoded as mono MP3, 128 kb/s, to site/demo/audio/<source>/orchestra-gpt_classical.mp3;
  * site/demo/manifest.json gets outputs["orchestra-gpt"]["classical"] and settings["orchestra-gpt"].

Needs the orchestra environment (orchestra/environment.yml; on Windows: basic-pitch with onnxruntime) and the
fluidsynth program on PATH. Demucs runs on the GPU when there is one. ffmpeg: FFMPEG env var or PATH.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import librosa
import numpy as np
import soundfile
import torch

from orchestra.compose import arrange, harp
from orchestra.data import BAR, WORK
from orchestra.listen import listen
from orchestra.play import synth, to_midi
from orchestra.train import load

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
MANIFEST = SITE / "demo/manifest.json"
METHOD, TARGET = "orchestra-gpt", "classical"
MP3_KBPS = 128


def render(model, src, dst):
    song = listen(src)
    audio, sr = synth(to_midi(arrange(model, song), song.bpm, song.lead, harp(song)))
    mono = audio.mean(1) if audio.ndim == 2 else audio
    seconds = librosa.get_duration(path=str(src))
    mono = np.concatenate([np.zeros(int(song.first_beat * sr)), mono])[:int(seconds * sr)]
    mono = 0.7 * mono / max(abs(mono).max(), 1e-9)
    ffmpeg = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "out.wav"
        soundfile.write(wav, mono, sr)
        subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(wav), "-ac", "1", "-codec:a", "libmp3lame",
                        "-b:a", f"{MP3_KBPS}k", str(dst)], check=True)
    return song


def main(names):
    if not (WORK / "model.pt").exists():
        sys.exit(f"No {WORK / 'model.pt'} here: run this from the folder where you ran `orchestra train`.")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    model = load()
    for source in manifest["sources"]:
        if source["genre"] == TARGET or (names and source["id"] not in names):
            continue
        rel = f"demo/audio/{source['id']}/{METHOD}_{TARGET}.mp3"
        song = render(model, SITE / source["audio"], SITE / rel)
        source["outputs"][METHOD] = {TARGET: rel}
        print(f"{source['id']}: {song.bpm:.0f} BPM, {song.steps // BAR} bars, {len(song.lead)} melody notes -> {rel}", flush=True)
    manifest["settings"][METHOD] = {
        "note": "Rendered with the team's orchestra/ pipeline (Demucs + Basic Pitch + librosa, the GPT, FluidSynth with "
                "GeneralUser GS); 16 versions per 2 bars, the one closest to the band kept; seed 0.",
        "target": TARGET,
        "device": "cuda" if torch.cuda.is_available() else "cpu",
    }
    MANIFEST.write_text(json.dumps(manifest, indent=1), encoding="utf-8")  # the same format as scripts/build_demo.py
    print(f"updated {MANIFEST.relative_to(ROOT)}")


if __name__ == "__main__":
    main(sys.argv[1:])
