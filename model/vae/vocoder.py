"""Mel -> audio. BigVGAN v2 (NVIDIA, MIT) if downloaded, otherwise Griffin-Lim.

    python -m vae.vocoder --download        # 489 MB, into data/models/ (or MINDSCAPE_BIGVGAN, a folder)

BigVGAN was trained on a large mix of speech, sound and music that includes MusicNet
recordings, so say so when presenting results made with it.
"""

import argparse
import contextlib
import io
import functools
import warnings
import hashlib
import json
import os
from pathlib import Path

import torch

from . import audio
from .config import DATA_DIR

REPO = "nvidia/bigvgan_v2_44khz_128band_512x"
REVISION = "95a9d1dcb12906c03edd938d77b9333d6ded7dfb"
FILES = {
    "config.json": "65b7f487bfaf15256056a75f6667ef5f640214c981922a111927873705ea4ddb",
    "bigvgan_generator.pt": "d9fe7ec6bd0b44ed9d66973d5012d8181c1570b01e5c72df51973e241dccd357",
}
# MINDSCAPE_BIGVGAN: a folder holding the two FILES elsewhere (the Mindscape app keeps it outside the repository).
MODEL_DIR = Path(os.environ["MINDSCAPE_BIGVGAN"]) if os.environ.get("MINDSCAPE_BIGVGAN") else \
    DATA_DIR / "models" / "bigvgan_v2_44khz_128band_512x"
CHOICES = ("auto", "bigvgan", "griffin-lim")


def available():
    return all((MODEL_DIR / name).exists() for name in FILES)


def download():
    from huggingface_hub import hf_hub_download

    for name, expected in FILES.items():
        path = hf_hub_download(REPO, name, revision=REVISION, local_dir=MODEL_DIR)
        digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
        if digest != expected:
            raise RuntimeError(f"{path} is not the BigVGAN file we tested (sha256 {digest})")


def choose(name):
    if name not in CHOICES:
        raise ValueError(f"unknown vocoder {name!r}; choose from {CHOICES}")
    if name == "auto":
        return "bigvgan" if available() else "griffin-lim"
    if name == "bigvgan" and not available():
        raise FileNotFoundError("BigVGAN weights not found; run `python -m vae.vocoder --download`")
    return name


def pick_device():
    if torch.cuda.is_available():
        return "cuda"
    return "mps" if torch.backends.mps.is_available() else "cpu"


@functools.lru_cache(maxsize=2)
def load(device):
    from third_party.bigvgan.bigvgan import BigVGAN
    from third_party.bigvgan.env import AttrDict

    config = AttrDict(json.loads((MODEL_DIR / "config.json").read_text()))
    with warnings.catch_warnings():  # upstream uses the older weight_norm API
        warnings.simplefilter("ignore", FutureWarning)
        model = BigVGAN(config)
    saved = torch.load(MODEL_DIR / "bigvgan_generator.pt", map_location="cpu", weights_only=True)
    model.load_state_dict(saved["generator"])
    with contextlib.redirect_stdout(io.StringIO()):  # it prints "Removing weight norm..."
        model.remove_weight_norm()
    return model.eval().to(device)


@torch.no_grad()
def mel_to_audio(mel, vocoder="auto", device=None):
    """(128, frames) log-mel -> (frames * 512,) waveform on the CPU."""
    if choose(vocoder) == "griffin-lim":
        return audio.mel_to_audio(mel).cpu()
    device = device or pick_device()
    wav = load(device)(mel.float().to(device)[None])[0, 0]
    return wav.clamp(-1, 1).cpu()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--download", action="store_true")
    if parser.parse_args().download:
        download()
        print("BigVGAN ready in", MODEL_DIR)
