"""Constants shared by data preparation, training and inference."""

from pathlib import Path

# These must equal BigVGAN v2's 44 kHz / 128 band / 512x config, so that the
# vocoder can be swapped in later without retraining.
SAMPLE_RATE = 44100
N_FFT = 2048
HOP = 512
WIN = 2048
N_MELS = 128

GENRES = ("classical", "pop")  # append here to add a genre
CROP_FRAMES = 256  # 2.97 s

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"  # ignored by git
RUNS_DIR = ROOT / "runs"  # ignored by git
