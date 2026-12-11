"""Audio <-> mel conversion and the chroma content metric."""

import math
import os
import shutil
import subprocess
from functools import lru_cache

import numpy as np
import torch
import torchaudio.functional as AF
from scipy.io import wavfile

from .config import HOP, N_FFT, N_MELS, SAMPLE_RATE, WIN

TARGET_RMS_DB = -23.0


@lru_cache(maxsize=4)
def _filters(device):
    return AF.melscale_fbanks(
        N_FFT // 2 + 1, 0.0, SAMPLE_RATE / 2, N_MELS, SAMPLE_RATE, norm="slaney", mel_scale="slaney"
    ).T.to(device)


def log_mel(wav):
    """The formula BigVGAN uses: (samples,) -> (128, frames)."""
    pad = (N_FFT - HOP) // 2
    x = torch.nn.functional.pad(wav[None, None], (pad, pad), mode="reflect")[0]
    window = torch.hann_window(WIN, device=wav.device)
    spec = torch.stft(x, N_FFT, HOP, WIN, window, center=False, return_complex=True)
    magnitude = torch.sqrt(spec.abs().pow(2) + 1e-9)
    return torch.log(torch.clamp(_filters(str(wav.device)) @ magnitude, min=1e-5))[0]


def mel_to_audio(mel, iterations=64):
    """Griffin-Lim: a training-free stand-in for a neural vocoder."""
    fb = _filters(str(mel.device))
    target = mel.exp()
    # Non-negative least squares by multiplicative updates (mel bands -> FFT bins).
    linear = fb.T @ target
    top = fb.T @ target
    for _ in range(80):
        linear = linear * top / (fb.T @ (fb @ linear) + 1e-9)
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(0)
        wav = AF.griffinlim(
            linear[None],
            window=torch.hann_window(WIN, device=mel.device),
            n_fft=N_FFT,
            hop_length=HOP,
            win_length=WIN,
            power=1.0,
            n_iter=iterations,
            momentum=0.99,
            length=None,
            rand_init=True,
        )[0]
    return torch.nn.functional.pad(wav, (0, mel.shape[1] * HOP - len(wav)))


def sound_bounds(wav):
    """First and one-past-last sample that is not silence."""
    peak = wav.abs().max()
    if peak < 1e-5:
        raise ValueError("audio is silent")
    loud = torch.nonzero(wav.abs() > peak * 10 ** (-50 / 20))[:, 0]
    return int(loud[0]), int(loud[-1]) + 1


def level(wav):
    """Same loudness for every clip, so loudness cannot stand in for genre."""
    wav = wav * (10 ** (TARGET_RMS_DB / 20) / wav.pow(2).mean().sqrt())
    return wav * min(1.0, 0.99 / float(wav.abs().max()))


def trim_and_level(wav):
    first, last = sound_bounds(wav)
    return level(wav[first:last])


def chroma(wav, n_fft=8192, hop=2048):
    """(samples,) -> (12, frames): energy per note name, C first."""
    window = torch.hann_window(n_fft, device=wav.device)
    power = torch.stft(wav, n_fft, hop, window=window, return_complex=True).abs().pow(2)
    hz = torch.fft.rfftfreq(n_fft, 1 / SAMPLE_RATE).to(wav.device)
    keep = (hz >= 55) & (hz <= 2000)
    note = (torch.round(12 * torch.log2(hz[keep] / 440)).long() + 9) % 12
    out = torch.zeros(12, power.shape[1], device=wav.device)
    return out.index_add_(0, note, power[keep])


def chroma_similarity(a, b):
    """1 = same notes over time, about 0 = unrelated."""
    n = min(len(a), len(b))
    x, y = chroma(a[:n]).sqrt(), chroma(b[:n]).sqrt()
    x, y = x - x.mean(0), y - y.mean(0)
    audible = (x.norm(dim=0) > 1e-4) & (y.norm(dim=0) > 1e-4)
    if not audible.any():
        return math.nan
    return float(torch.cosine_similarity(x[:, audible], y[:, audible], dim=0).mean())


def ffmpeg_exe():
    """$FFMPEG, else ffmpeg on PATH, else the binary bundled with imageio-ffmpeg (if installed)."""
    exe = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return "ffmpeg"


def read_audio(path, seconds=None):
    """Decode anything ffmpeg understands to 44.1 kHz mono."""
    command = [ffmpeg_exe(), "-v", "error", "-i", str(path)]
    if seconds:
        command += ["-t", str(seconds)]
    command += ["-f", "f32le", "-ac", "1", "-ar", str(SAMPLE_RATE), "-"]
    raw = subprocess.run(command, check=True, capture_output=True).stdout
    return torch.from_numpy(np.frombuffer(raw, dtype="<f4").copy())


def write_wav(path, wav):
    wav = wav.detach().cpu()
    wav = wav / max(1.0, float(wav.abs().max()) / 0.99)
    wavfile.write(str(path), SAMPLE_RATE, (wav.numpy() * 32767).astype("int16"))
