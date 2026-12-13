"""Check that the browser VAE (site/js/vae) reproduces the Python model (model/vae).

    python scripts/parity/vae_parity.py --checkpoint model/runs/demo/best.pt --clip some.wav

Runs both on the same 44.1 kHz mono samples and reports:
  mel        max |JS log-mel - audio.log_mel|                      (want < 1e-3)
  transfer   max |JS transferred mel - Bundle.transfer|           (want < 1e-3)
  vocoder    max |JS Griffin-Lim - torchaudio's algorithm| when both start from the same seeded
             phases, in float64 (want < 1e-3 of full scale). With different random starts two Griffin-Lim runs
             legitimately differ; that seed-to-seed spread is reported for context.
Needs ffmpeg on PATH (vae.audio.read_audio) and node with onnxruntime-web (ORT_WEB=path or installed).
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "model"))

from vae import audio  # noqa: E402
from vae.config import HOP, N_FFT, WIN  # noqa: E402
from vae.transfer import Bundle  # noqa: E402


def f32(path):
    return torch.from_numpy(np.fromfile(path, dtype="<f4").copy())


def mulberry32(seed):
    """Same generator as dsp.js, so both sides start Griffin-Lim from identical phases."""
    a = seed & 0xFFFFFFFF

    def rand():
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = a
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296

    return rand


def griffin_lim(spec, angles, n_iter=64, momentum=0.99):
    """torchaudio.functional.griffinlim's loop with the starting phases passed in."""
    window = torch.hann_window(WIN, dtype=spec.dtype)
    momentum = momentum / (1 + momentum)
    tprev = torch.tensor(0.0)
    kw = dict(n_fft=N_FFT, hop_length=HOP, win_length=WIN, window=window)
    for _ in range(n_iter):
        inverse = torch.istft(spec * angles, length=None, **kw)
        rebuilt = torch.stft(inverse, center=True, pad_mode="reflect", normalized=False, onesided=True,
                             return_complex=True, **kw)
        angles = rebuilt - tprev.mul_(momentum)
        angles = angles.div(angles.abs().add(1e-16))
        tprev = rebuilt
    return torch.istft(spec * angles, length=None, **kw)


def nnls_linear(mel):
    """The mel -> linear step of audio.mel_to_audio (in mel's dtype; the JS port works in float64)."""
    fb = audio._filters("cpu").to(mel.dtype)
    target = mel.exp()
    linear = fb.T @ target
    top = fb.T @ target
    for _ in range(80):
        linear = linear * top / (fb.T @ (fb @ linear) + 1e-9)
    return linear


def seeded_vocoder(mel):
    """Float64 reference: Griffin-Lim with momentum 0.99 amplifies float32 rounding, so compare in float64."""
    linear = nnls_linear(mel.double()).float().double()  # JS stores the linear spectrogram as float32
    frames = mel.shape[1]
    rand = mulberry32(0)
    vals = np.array([rand() for _ in range(2 * frames * linear.shape[0])], dtype=np.float32)
    re = torch.from_numpy(vals[0::2].reshape(frames, -1).T.copy())
    im = torch.from_numpy(vals[1::2].reshape(frames, -1).T.copy())
    wav = griffin_lim(linear, torch.complex(re, im).to(torch.complex128)).float()
    wav = torch.nn.functional.pad(wav, (0, frames * HOP - len(wav)))
    return wav / max(1.0, float(wav.abs().max()) / 0.99)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--checkpoint", default=str(ROOT / "model/runs/demo/best.pt"))
    parser.add_argument("--clip", required=True)
    parser.add_argument("--genre", default="jazz")
    parser.add_argument("--strength", type=float, default=0.7)
    parser.add_argument("--seconds", type=float, default=30)
    args = parser.parse_args()

    site = ROOT / "site"
    meta = json.loads((site / "models/vae/vae_meta.json").read_text())
    example = meta["default_example"][meta["genres"].index(args.genre)]
    bundle = Bundle.load(args.checkpoint, "cpu")

    wav = audio.read_audio(args.clip, args.seconds)
    leveled = audio.trim_and_level(wav)
    mel = audio.log_mel(leveled)
    tmel = bundle.transfer(mel, args.genre, args.strength, example)
    py_wav = audio.mel_to_audio(tmel)

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        wav.numpy().astype("<f4").tofile(work / "input.f32")
        (work / "job.json").write_text(json.dumps({"genre": args.genre, "strength": args.strength, "example": example}))
        subprocess.run(["node", str(Path(__file__).with_name("vae_parity_node.js")), str(work), str(site)],
                       check=True, env=os.environ.copy())
        js_mel = f32(work / "js_mel.f32").reshape(128, -1)
        js_tmel = f32(work / "js_tmel.f32").reshape(128, -1)
        js_wav = f32(work / "js_wav.f32")
        timing = json.loads((work / "js_timing.json").read_text())

    torch.manual_seed(1)  # audio.mel_to_audio always uses seed 0; a second start shows the normal spread
    linear = nnls_linear(tmel)
    py_wav_seed1 = griffin_lim(linear, torch.rand(linear.shape, dtype=torch.complex64))
    seeded = seeded_vocoder(js_tmel)

    report = {
        "frames": [tuple(mel.shape), tuple(js_mel.shape)],
        "mel_max_err": float((js_mel - mel).abs().max()),
        "transfer_max_err": float((js_tmel - tmel).abs().max()),
        "wav_len": [len(py_wav), len(js_wav)],
        "vocoder_exact_max_err": float((js_wav - seeded).abs().max()),
        "vocoder_exact_peak": float(seeded.abs().max()),
        "vocoder_chroma_js_vs_py": audio.chroma_similarity(js_wav, py_wav),
        "vocoder_chroma_py_seed0_vs_seed1": audio.chroma_similarity(py_wav[: len(py_wav_seed1)], py_wav_seed1),
        "content_chroma_py": audio.chroma_similarity(py_wav, leveled[: len(py_wav)]),
        "content_chroma_js": audio.chroma_similarity(js_wav, leveled[: len(js_wav)]),
        "js_seconds": timing,
    }
    print(json.dumps(report, indent=1))
    ok = report["mel_max_err"] < 1e-3 and report["transfer_max_err"] < 1e-3 and report["vocoder_exact_max_err"] < 1e-3
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
