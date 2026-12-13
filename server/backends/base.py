"""What every backend shares: the adapter contract (docs/engineering/CONSTITUTION.md §4.1) and audio helpers."""

import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable, Optional

import numpy as np

Progress = Callable[[str, float], None]


class Backend:
    """One model behind the contract. load() may be slow; transform() runs one job at a time."""

    id = "base"

    def __init__(self, settings: dict, config: dict):
        self.settings = settings or {}
        self.config = config
        self.ready = False
        self.reason = "not loaded yet"
        self.device = None
        self.detail = None
        self.detail_last = None  # optional: what the last transform() used, returned with the job

    def load(self) -> None:
        raise NotImplementedError

    def transform(self, input_path: Path, out_dir: Path, target: str, strength: float, preset: str,
                  prompt: Optional[str], seed: Optional[int], progress: Progress) -> Path:
        raise NotImplementedError

    def status(self) -> dict:
        out = {"ready": self.ready}
        if not self.ready:
            out["reason"] = self.reason
        if self.device:
            out["device"] = self.device
        if self.detail:
            out["detail"] = self.detail
        return out

    # Helpers -----------------------------------------------------------------------------
    def param(self, preset: str, name: str):
        """The preset's parameter for this model, from site/js/config.js (single source of truth)."""
        method = next(m for m in self.config["methods"] if m["id"] == self.id)
        return method["params"][preset][name]

    def caption(self, target: str, prompt: Optional[str]) -> str:
        captions = self.settings.get("captions") or {}
        text = captions.get(target) or target
        if prompt and prompt.strip():
            text = f"{text}, {prompt.strip()[:200]}"
        return text


def ffmpeg() -> str:
    exe = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError as err:
        raise RuntimeError("ffmpeg not found: install it or `pip install imageio-ffmpeg`") from err


def read_mono(path: Path, rate: int, seconds: Optional[float] = None) -> np.ndarray:
    command = [ffmpeg(), "-v", "error", "-i", str(path)]
    if seconds:
        command += ["-t", str(seconds)]
    command += ["-f", "f32le", "-ac", "1", "-ar", str(rate), "-"]
    raw = subprocess.run(command, check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype="<f4").copy()


def write_wav(path: Path, wav: np.ndarray, rate: int) -> Path:
    from scipy.io import wavfile

    wav = np.asarray(wav, dtype=np.float32)
    if wav.ndim == 2 and wav.shape[0] < wav.shape[1]:
        wav = wav.T  # (channels, samples) -> (samples, channels)
    peak = float(np.abs(wav).max()) if wav.size else 0.0
    if peak > 0.99:
        wav = wav * (0.99 / peak)
    wavfile.write(str(path), rate, (wav * 32767).astype(np.int16))
    return path
