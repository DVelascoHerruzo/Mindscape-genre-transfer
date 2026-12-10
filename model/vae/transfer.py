"""Apply a trained VAE to a clip.

    python -m vae.transfer song.mp3 --to pop --strength 0.66 --out styled.wav
    python -m vae.transfer song.mp3 --to classical --example 3     # style of one real piece
"""

import argparse
from dataclasses import asdict, dataclass

import torch
from torch.nn import functional as F

from . import audio, vocoder
from .config import CROP_FRAMES, GENRES, RUNS_DIR
from .networks import ModelConfig, StyleVAE


def move_style(z, target, strength):
    return (1 - strength) * z + strength * target


def in_windows(fn, mel, size=CROP_FRAMES, overlap=32):
    """Process any length in training-sized windows and cross-fade the joins."""
    frames = mel.shape[1]
    padded = F.pad(mel[None], (0, max(0, size - frames)), mode="replicate")[0]
    length = padded.shape[1]
    starts = list(range(0, length - size, size - overlap)) + [length - size]
    ramp = torch.ones(size, device=mel.device)
    ramp[:overlap] = torch.linspace(1 / overlap, 1, overlap, device=mel.device)
    ramp[-overlap:] = ramp[:overlap].flip(0)

    out, weight = torch.zeros_like(padded), torch.zeros(length, device=mel.device)
    for start in starts:
        out[:, start : start + size] += fn(padded[:, start : start + size]) * ramp
        weight[start : start + size] += ramp
    return (out / weight)[:, :frames]


@dataclass
class Bundle:
    """Everything inference needs: weights, normalisation and the target styles.

    centroids: (genres, style_dim), the average style of each genre.
    examples: (genres, count, style_dim), styles of individual training pieces. An average of many
    instrument line-ups matches no real line-up, so one real piece can be the sharper target.
    """

    model: StyleVAE
    mean: torch.Tensor
    std: torch.Tensor
    centroids: torch.Tensor
    genres: tuple = GENRES
    examples: torch.Tensor = None

    def save(self, path):
        torch.save(
            {
                "config": asdict(self.model.cfg),
                "weights": {k: v.cpu() for k, v in self.model.state_dict().items()},
                "mean": self.mean.cpu(),
                "std": self.std.cpu(),
                "centroids": self.centroids.cpu(),
                "genres": list(self.genres),
                "examples": None if self.examples is None else self.examples.cpu(),
            },
            path,
        )

    @classmethod
    def load(cls, path, device):
        saved = torch.load(path, map_location=device, weights_only=True)
        model = StyleVAE(ModelConfig(**saved["config"])).to(device).eval()
        model.load_state_dict(saved["weights"])
        return cls(model, saved["mean"], saved["std"], saved["centroids"], tuple(saved["genres"]),
                   saved.get("examples"))

    def target_style(self, genre, example=None):
        if genre not in self.genres:
            raise ValueError(f"unknown genre {genre!r}; choose from {self.genres}")
        index = self.genres.index(genre)
        if example is None:
            return self.centroids[index]
        if self.examples is None:
            raise ValueError("this checkpoint has no example styles; run `python -m vae.train --add-examples PATH`")
        return self.examples[index, example % self.examples.shape[1]]

    @torch.no_grad()
    def transfer(self, mel, genre, strength, example=None):
        """example=None: move toward the genre average; example=k: toward training piece k's style."""
        target = self.target_style(genre, example)

        def convert(window):
            x = ((window - self.mean[:, None]) / self.std[:, None])[None]
            content, _ = self.model.encode_content(x)
            style, _ = self.model.encode_style(x)
            y = self.model.decode(content, move_style(style, target, strength))[0]
            return y * self.std[:, None] + self.mean[:, None]

        return in_windows(convert, mel)


def pick_device():
    if torch.cuda.is_available():
        return "cuda"
    return "mps" if torch.backends.mps.is_available() else "cpu"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("input")
    parser.add_argument("--to", required=True, choices=GENRES)
    parser.add_argument("--strength", type=float, default=1.0)
    parser.add_argument("--example", type=int, default=None, help="use one real piece's style instead of the average")
    parser.add_argument("--checkpoint", default=str(RUNS_DIR / "v2" / "best.pt"))
    parser.add_argument("--out", default="styled.wav")
    parser.add_argument("--seconds", type=float, default=30.0)
    parser.add_argument("--vocoder", choices=vocoder.CHOICES, default="auto",
                        help="auto = BigVGAN if downloaded, else Griffin-Lim")
    args = parser.parse_args()

    device = pick_device()
    bundle = Bundle.load(args.checkpoint, device)
    wav = audio.trim_and_level(audio.read_audio(args.input, args.seconds))
    mel = bundle.transfer(audio.log_mel(wav).to(device), args.to, args.strength, args.example)
    used = vocoder.choose(args.vocoder)
    audio.write_wav(args.out, vocoder.mel_to_audio(mel, used, device))
    print(f"wrote {args.out} ({used})")


if __name__ == "__main__":
    main()
