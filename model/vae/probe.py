"""An independent genre judge. It is never used to train or steer the VAE.

A plain classifier here gives noise with classical tone colour P(classical) = 1.00.
So this one (1) cannot see static tone colour, and (2) has an extra "not music"
answer, learnt from noise, so that it is not forced to pick a genre.

A second, "blur-robust" judge (--robust) is trained the same way, except half of each real batch
is smoothed and flattened first, so that a blurry but otherwise classical clip still sounds classical.
It was added after the VAE's own rebuilds of real classical clips were judged metal (runs/g4_plan.txt).

    python -m vae.probe
    python -m vae.probe --robust
"""

import argparse

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from .config import N_MELS, PROBE_PATH, PROCESSED_DIR, ROBUST_PROBE_PATH
from .dataset import MelDataset
from .transfer import pick_device

FRAMES = 128


class Probe(nn.Module):
    def __init__(self, n_genres=2):
        super().__init__()
        layers, channels = [], 1
        for out in (16, 32, 64, 64):
            layers += [nn.Conv2d(channels, out, 3, stride=2, padding=1), nn.GroupNorm(4, out), nn.GELU()]
            channels = out
        self.body = nn.Sequential(*layers)
        self.head = nn.Linear(channels, n_genres + 1)  # the last answer is "not music"
        self.register_buffer("std", torch.ones(N_MELS))

    def forward(self, x):
        x = (x - x.mean(2, keepdim=True)) / self.std[:, None]
        return self.head(self.body(x[:, None]).mean((2, 3)))


def not_music(count, stats):
    """Noise of varying loudness and smoothness, and flat spectra, in either genre's colour."""
    out = []
    for i in range(count):
        mean, std = stats[i % len(stats)]
        noise = torch.randn(N_MELS, FRAMES)
        width = int(torch.randint(0, 4, ()))  # 0 = white, higher = smoother
        if width:
            noise = F.avg_pool1d(noise[None], 2 * width + 1, 1, width)[0]
        if i % 7 == 0:
            noise = noise * 0.02  # almost a still spectrum
        out.append(mean[:, None] + float(torch.rand(()) * 1.5 + 0.2) * std[:, None] * noise)
    return torch.stack(out)


def smooth(x, sigma, dim):
    """Gaussian smoothing of a (mels, frames) tensor along one axis, edges replicated."""
    if sigma < 0.1:
        return x
    radius = int(3 * sigma + 0.5)
    kernel = torch.exp(-0.5 * (torch.arange(-radius, radius + 1) / sigma) ** 2)
    kernel = (kernel / kernel.sum())[None, None]
    rows = x if dim == 1 else x.T
    rows = F.conv1d(F.pad(rows[:, None], (radius, radius), mode="replicate"), kernel)[:, 0]
    return rows if dim == 1 else rows.T


def degrade(x, generator):
    """Blur over time and frequency and reduce contrast. Ranges fixed in runs/g4_plan.txt."""
    out = []
    for mel in x:
        u = torch.rand(3, generator=generator)
        mel = smooth(mel, float(0.5 + 2.5 * u[0]), dim=1)
        mel = smooth(mel, float(2.0 * u[1]), dim=0)
        mean = mel.mean(1, keepdim=True)
        out.append(mean + float(0.6 + 0.4 * u[2]) * (mel - mean))
    return torch.stack(out)


def fit(data_dir, device, steps=3000, batch=32, robust=False):
    torch.manual_seed(123)
    generator = torch.Generator().manual_seed(7)  # only used when robust; leaves the first judge unchanged
    rng = np.random.default_rng(123)
    training, validation = MelDataset(data_dir, "train"), MelDataset(data_dir, "val")
    model = Probe(len(training.genres)).to(device)
    stats = training.genre_stats()
    model.std.copy_(training.stats()[1].to(device))

    optimiser = torch.optim.AdamW(model.parameters(), 2e-3)
    for _ in range(steps):
        x, y = training.batch(batch, FRAMES, rng)
        if robust:
            x[: batch // 2] = degrade(x[: batch // 2], generator)
        fake = not_music(batch // 2, stats)
        x = torch.cat([x, fake])
        y = torch.cat([y, torch.full((len(fake),), len(training.genres))])
        loss = F.cross_entropy(model(x.to(device)), y.to(device))
        optimiser.zero_grad(set_to_none=True)
        loss.backward()
        optimiser.step()

    model.eval()
    correct = 0
    with torch.no_grad():
        for _ in range(16):
            x, y = validation.batch(batch, FRAMES, rng)
            correct += int((model(x.to(device)).argmax(1).cpu() == y).sum())
    return model, correct / (16 * batch)


@torch.no_grad()
def genre_probs(model, mel):
    """Mean probabilities over a whole clip: one per genre, then "not music"."""
    if mel.shape[1] < FRAMES:
        mel = F.pad(mel[None], (0, FRAMES - mel.shape[1]), mode="replicate")[0]
    crops = [mel[:, i : i + FRAMES] for i in range(0, mel.shape[1] - FRAMES + 1, FRAMES)]
    return model(torch.stack(crops)).softmax(1).mean(0)


def load(path, n_genres, device):
    judge = Probe(n_genres).to(device).eval()
    judge.load_state_dict(torch.load(path, map_location=device, weights_only=True))
    return judge


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--robust", action="store_true", help="train the blur-robust second judge")
    args = parser.parse_args()
    path = ROBUST_PROBE_PATH if args.robust else PROBE_PATH
    device = pick_device()
    model, accuracy = fit(PROCESSED_DIR, device, robust=args.robust)
    path.parent.mkdir(exist_ok=True)
    torch.save({k: v.cpu() for k, v in model.state_dict().items()}, path)
    print(f"probe validation accuracy {accuracy:.3f} -> {path.name}")


if __name__ == "__main__":
    main()
