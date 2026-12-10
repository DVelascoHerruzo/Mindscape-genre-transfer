"""Random, genre-balanced crops from the cached mels."""

import json
from pathlib import Path

import numpy as np
import torch


class MelDataset:
    def __init__(self, root, split, genres=None, pairs=False):
        """genres defaults to the genres the data was built with, in the same order."""
        self.root = Path(root)
        path = self.root / "manifest.json"
        if not path.exists():
            raise FileNotFoundError(f"{path} not found; run `python -m vae.prepare` first")
        manifest = json.loads(path.read_text())
        self.genres = genres = tuple(manifest["genres"] if genres is None else genres)
        self.items = [i for i in manifest["items"] if i["split"] == split]
        self.mels = [np.load(self.root / i["mel"]).astype("float32") for i in self.items]
        self.by_genre = [[n for n, i in enumerate(self.items) if i["genre"] == g] for g in genres]
        for genre, members in zip(genres, self.by_genre):
            if not members:
                raise ValueError(f"no {split} data for {genre}")
        # pairs[n]: (genre index, mel) for each restyled version of item n, kept as float16
        self.pairs = [[] for _ in self.items]
        if pairs:
            for n, item in enumerate(self.items):
                for genre, paths in item.get("references", {}).items():
                    for path in paths:
                        mel = np.load(self.root / path)
                        if mel.shape != self.mels[n].shape:
                            raise ValueError(f"{path} is not aligned with {item['mel']}")
                        self.pairs[n].append((genres.index(genre), mel))
        frames = [np.array([self.mels[n].shape[1] for n in m], dtype=float) for m in self.by_genre]
        self.weights = [f / f.sum() for f in frames]

    def batch(self, size, frames, rng):
        xs, ys = [], []
        for i in range(size):
            genre = i % len(self.genres)
            mel = self.mels[rng.choice(self.by_genre[genre], p=self.weights[genre])]
            if mel.shape[1] < frames:
                mel = np.pad(mel, ((0, 0), (0, frames - mel.shape[1])), mode="edge")
            start = rng.integers(0, mel.shape[1] - frames + 1)
            xs.append(mel[:, start : start + frames])
            ys.append(genre)
        return torch.from_numpy(np.stack(xs)), torch.tensor(ys)

    def paired_batch(self, size, frames, rng, rate):
        """(clip, what to produce, genre of what to produce).

        With probability `rate` the target is the same moment re-played on another genre's
        instruments; otherwise it is the clip itself.
        """
        xs, targets, labels = [], [], []
        for i in range(size):
            genre = i % len(self.genres)
            n = rng.choice(self.by_genre[genre], p=self.weights[genre])
            start = rng.integers(0, max(self.mels[n].shape[1], frames) - frames + 1)
            x = target = crop(self.mels[n], start, frames)
            label = genre
            if self.pairs[n] and rng.random() < rate:
                label, mel = self.pairs[n][rng.integers(len(self.pairs[n]))]
                target = crop(mel, start, frames)
            xs.append(x)
            targets.append(target)
            labels.append(label)
        return torch.from_numpy(np.stack(xs)), torch.from_numpy(np.stack(targets)), torch.tensor(labels)

    def genre_stats(self):
        """Per-band mean and std for each genre."""
        out = []
        for members in self.by_genre:
            n = sum(self.mels[i].shape[1] for i in members)
            total = sum(self.mels[i].astype("float64").sum(1) for i in members)
            square = sum((self.mels[i].astype("float64") ** 2).sum(1) for i in members)
            mean = total / n
            out.append((mean, np.sqrt(np.maximum(square / n - mean**2, 0))))
        return [(torch.tensor(m).float(), torch.tensor(s).float()) for m, s in out]

    def stats(self):
        """Normalisation that gives each genre equal weight, however much data it has."""
        means, stds = (torch.stack(v) for v in zip(*self.genre_stats()))
        mean = means.mean(0)
        variance = (stds**2 + means**2).mean(0) - mean**2
        return mean, variance.clamp_min(0).sqrt().clamp_min(0.1)


def crop(mel, start, frames):
    if mel.shape[1] < frames:
        mel = np.pad(mel, ((0, 0), (0, frames - mel.shape[1])), mode="edge")
    return mel[:, start : start + frames].astype("float32")
