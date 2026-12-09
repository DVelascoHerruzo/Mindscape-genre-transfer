"""Train the VAE.

    python -m vae.train --name v1
    python -m vae.train --name ae --beta 0 --gamma 0     # plain autoencoder for comparison
    python -m vae.train --name paired --pair 0.5         # half the time, learn source -> restyled

--pair: chance that a training example is a pair (the clip, and the same notes re-played on the
other genre's instruments, drums dropped for classical). The model gets content from the clip and
style from the restyled version, and must produce the restyled version. 0 = reconstruction only.
"""

import argparse
import json
import time
from dataclasses import asdict, dataclass, fields
from pathlib import Path

import numpy as np
import torch

from . import losses
from .config import CROP_FRAMES, DATA_DIR, RUNS_DIR
from .dataset import MelDataset
from .networks import ModelConfig, StyleVAE
from .transfer import Bundle, pick_device


@dataclass
class TrainConfig:
    steps: int = 6000
    batch: int = 32
    crop: int = CROP_FRAMES
    lr: float = 3e-4
    beta: float = 0.1
    gamma: float = 0.1
    warmup: int = 1500
    eval_every: int = 500
    seed: int = 0
    width: int = 256
    content_dim: int = 32
    style_dim: int = 32
    blocks: int = 2
    pair: float = 0.0


def draw(data, cfg, rng, normalise, device):
    """(input, target, target genre). Without pairing the target is the input."""
    if cfg.pair:
        x, target, y = data.paired_batch(cfg.batch, cfg.crop, rng, cfg.pair)
        return normalise(x.to(device)), normalise(target.to(device)), y.to(device)
    x, y = data.batch(cfg.batch, cfg.crop, rng)  # unchanged, so earlier runs reproduce
    x = normalise(x.to(device))
    return x, x, y.to(device)


@torch.no_grad()
def validate(model, data, normalise, cfg, device, batches=12):
    rng, totals = np.random.default_rng(1), {}
    for _ in range(batches):
        x, target, y = draw(data, cfg, rng, normalise, device)
        out = model(x, sample=False, style_source=target)
        parts = losses.vae_loss(out, target, y, cfg.beta, cfg.gamma)
        parts["genre_accuracy"] = (out.logits.argmax(1) == y).float().mean()
        for key, value in parts.items():
            totals[key] = totals.get(key, 0.0) + float(value) / batches
    return totals


@torch.no_grad()
def style_centroids(model, data, normalise, cfg, device, batches=40):
    """The average style of each genre: where strength = 1 lands."""
    rng = np.random.default_rng(2)
    total = torch.zeros(len(data.genres), cfg.style_dim, device=device)
    count = torch.zeros(len(data.genres), device=device)
    for _ in range(batches):
        x, y = data.batch(cfg.batch, cfg.crop, rng)
        mu, _ = model.encode_style(normalise(x.to(device)))
        total.index_add_(0, y.to(device), mu)
        count.index_add_(0, y.to(device), torch.ones(len(y), device=device))
    return total / count[:, None]


EXAMPLES = 8  # example styles kept per genre


def example_pieces(data, count=EXAMPLES, seed=3):
    """Up to `count` items per genre, each from a different piece, in the original key if possible."""
    rng, chosen = np.random.default_rng(seed), []
    for members in data.by_genre:
        first = {}
        for n in sorted(members, key=lambda n: abs(data.items[n].get("shift", 0))):
            first.setdefault(data.items[n]["id"], n)
        pieces = sorted(first.values())
        chosen.append([int(n) for n in rng.choice(pieces, min(count, len(pieces)), replace=False)])
    return chosen


@torch.no_grad()
def style_examples(model, data, normalise, crop, device, count=EXAMPLES):
    """(genres, count, style_dim): each example is one piece's style, averaged over its windows."""
    out = []
    for members in example_pieces(data, count):
        styles = []
        for n in members:
            mel = torch.from_numpy(data.mels[n]).to(device)
            starts = np.linspace(0, max(0, mel.shape[1] - crop), 8).astype(int)
            windows = torch.stack([mel[:, s : s + crop] for s in starts]) if mel.shape[1] >= crop else mel[None]
            styles.append(model.encode_style(normalise(windows))[0].mean(0))
        while len(styles) < count:  # a genre with fewer pieces repeats its examples
            styles.append(styles[len(styles) % len(members)])
        out.append(torch.stack(styles))
    return torch.stack(out)


def add_examples(path, data_dir, device):
    """Give an older checkpoint example styles, without retraining."""
    bundle = Bundle.load(path, device)
    data = MelDataset(data_dir, "train")

    def normalise(x):
        return (x - bundle.mean[:, None]) / bundle.std[:, None]

    bundle.examples = style_examples(bundle.model, data, normalise, CROP_FRAMES, device)
    bundle.save(path)


def run(cfg, data_dir, out_dir, device, log=print):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(cfg.seed)
    rng = np.random.default_rng(cfg.seed)

    paired = cfg.pair > 0
    training, validation = MelDataset(data_dir, "train", pairs=paired), MelDataset(data_dir, "val", pairs=paired)
    mean, std = (v.to(device) for v in training.stats())

    def normalise(x):
        return (x - mean[:, None]) / std[:, None]

    shape = ModelConfig(cfg.width, cfg.content_dim, cfg.style_dim, cfg.blocks, len(training.genres))
    model = StyleVAE(shape).to(device)
    optimiser = torch.optim.AdamW(model.parameters(), cfg.lr, weight_decay=1e-4)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimiser, cfg.steps, eta_min=cfg.lr / 20)
    (out_dir / "config.json").write_text(json.dumps(asdict(cfg), indent=1))
    log(f"device={device} parameters={sum(p.numel() for p in model.parameters()):,}")

    best, started = float("inf"), time.time()
    with open(out_dir / "log.jsonl", "w") as history:
        for step in range(1, cfg.steps + 1):
            x, target, y = draw(training, cfg, rng, normalise, device)
            beta = cfg.beta * losses.warmup(step, cfg.warmup)
            parts = losses.vae_loss(model(x, style_source=target), target, y, beta, cfg.gamma)
            optimiser.zero_grad(set_to_none=True)
            parts["total"].backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            optimiser.step()
            schedule.step()

            if step % cfg.eval_every and step != cfg.steps:
                continue
            model.eval()
            row = {"step": step, "seconds": round(time.time() - started, 1), "beta": beta}
            row.update({f"train_{k}": float(v.detach()) for k, v in parts.items()})
            row.update({f"val_{k}": v for k, v in validate(model, validation, normalise, cfg, device).items()})
            history.write(json.dumps(row) + "\n")
            history.flush()
            bundle = Bundle(
                model, mean, std, style_centroids(model, training, normalise, cfg, device), training.genres,
                style_examples(model, training, normalise, cfg.crop, device),
            )
            bundle.save(out_dir / "last.pt")
            # Before warm-up ends KL is cheap, so those scores are not comparable.
            if step >= min(cfg.warmup, cfg.steps) and row["val_total"] < best:
                best = row["val_total"]
                bundle.save(out_dir / "best.pt")
            log(
                "step {step:5} {seconds:6.0f}s train_l1={train_l1:.3f} val_l1={val_l1:.3f} "
                "kl_c={val_kl_content:.2f} kl_s={val_kl_style:.2f} genre_acc={val_genre_accuracy:.2f}".format(**row)
            )
            model.train()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--name", default="v1")
    parser.add_argument("--add-examples", metavar="CHECKPOINT", help="only add example styles to a checkpoint")
    defaults = TrainConfig()
    for field in fields(TrainConfig):
        value = getattr(defaults, field.name)
        parser.add_argument("--" + field.name.replace("_", "-"), type=type(value), default=value)
    args = vars(parser.parse_args())
    name, checkpoint = args.pop("name"), args.pop("add_examples")
    if checkpoint:
        add_examples(checkpoint, DATA_DIR / "processed", pick_device())
        print("added example styles to", checkpoint)
        return
    run(TrainConfig(**args), DATA_DIR / "processed", RUNS_DIR / name, pick_device(),
        log=lambda line: print(line, flush=True))


if __name__ == "__main__":
    main()
