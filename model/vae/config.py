"""Constants shared by data preparation, training and inference."""

import os
from pathlib import Path

# These must equal BigVGAN v2's 44 kHz / 128 band / 512x config, so that the
# vocoder can be swapped in later without retraining.
SAMPLE_RATE = 44100
N_FFT = 2048
HOP = 512
WIN = 2048
N_MELS = 128

ALL_GENRES = ("classical", "pop", "metal", "jazz")
TWO_GENRES = ("classical", "pop")  # the v1 and v2 runs
# VAE_GENRES=classical,pop reproduces the two-genre runs; each genre set has its own data and judge.
GENRES = tuple(os.environ.get("VAE_GENRES", ",".join(ALL_GENRES)).split(","))
CROP_FRAMES = 256  # 2.97 s

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"  # ignored by git
RUNS_DIR = ROOT / "runs"  # ignored by git
_SUFFIX = "" if GENRES == TWO_GENRES else "_" + "_".join(GENRES)
PROCESSED_DIR = DATA_DIR / f"processed{_SUFFIX}"
PROBE_PATH = RUNS_DIR / f"probe{_SUFFIX}.pt"
ROBUST_PROBE_PATH = RUNS_DIR / f"probe{_SUFFIX}_robust.pt"  # second judge, trained on degraded clips too
