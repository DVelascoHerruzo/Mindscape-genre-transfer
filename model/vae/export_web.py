"""Export a trained VAE checkpoint for the website (ONNX Runtime Web).

    python -m vae.export_web --checkpoint runs/demo/best.pt --out ../site/models/vae

Writes three files:
    encoder.onnx    normalised mel (B, 128, 256) -> content_mu (B, 32, 64), style_mu (B, 32), logits (B, genres)
    decoder.onnx    content (B, 32, 64), style (B, 32) -> normalised mel (B, 128, 256)
    vae_meta.json   everything else the browser needs: normalisation, target styles, the mel
                    filterbank (sparse, so the browser's mels match audio.log_mel exactly), STFT
                    constants, a 2-D PCA of the style space and provenance.

The browser repeats vae.transfer.Bundle.transfer: windows of CROP_FRAMES with a cross-fade, the
encoder on each window, z_s' = (1 - strength) * z_s + strength * target, the decoder, then
Griffin-Lim. Means (mu) are used, never samples, exactly as in Bundle.transfer.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

from . import audio
from .config import CROP_FRAMES, HOP, N_FFT, N_MELS, SAMPLE_RATE, WIN
from .transfer import Bundle

OVERLAP = 32  # transfer.in_windows default
OPSET = 17


class Encoder(nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, x):
        content, _ = self.model.encode_content(x)
        style, _ = self.model.encode_style(x)
        return content, style, self.model.classifier(style)


class Decoder(nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, content, style):
        return self.model.decode(content, style)


def sparse_filterbank():
    """(128, 1025) Slaney filterbank as one [first_bin, weights...] row per mel band."""
    fb = audio._filters("cpu").numpy()
    rows = []
    for band in fb:
        nz = np.nonzero(band)[0]
        first, last = int(nz[0]), int(nz[-1]) + 1
        rows.append({"start": first, "w": [float(f"{v:.9g}") for v in band[first:last]]})
    return rows


def medoids(examples):
    """Index of the most typical example per genre (smallest summed distance to the others)."""
    out = []
    for genre in examples:
        d = torch.cdist(genre, genre).sum(1)
        out.append(int(d.argmin()))
    return out


def pca2(points):
    mean = points.mean(0)
    _, _, v = torch.linalg.svd(points - mean, full_matrices=False)
    return mean, v[:2]


def rounded(t, digits=7):
    return np.round(t.detach().cpu().numpy().astype(np.float64), digits).tolist()


def export(checkpoint, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    bundle = Bundle.load(checkpoint, "cpu")
    model = bundle.model.eval()
    if bundle.examples is None:
        raise SystemExit("this checkpoint has no example styles; run `python -m vae.train --add-examples PATH`")

    x = torch.randn(2, N_MELS, CROP_FRAMES)
    with torch.no_grad():
        content, style, _ = Encoder(model)(x)

    torch.onnx.export(
        Encoder(model), (x,), out_dir / "encoder.onnx", dynamo=False, opset_version=OPSET,
        input_names=["mel"], output_names=["content", "style", "logits"],
        dynamic_axes={"mel": {0: "batch"}, "content": {0: "batch"}, "style": {0: "batch"}, "logits": {0: "batch"}},
    )
    torch.onnx.export(
        Decoder(model), (content, style), out_dir / "decoder.onnx", dynamo=False, opset_version=OPSET,
        input_names=["content", "style"], output_names=["mel"],
        dynamic_axes={"content": {0: "batch"}, "style": {0: "batch"}, "mel": {0: "batch"}},
    )

    examples = bundle.examples.float()
    flat = examples.reshape(-1, examples.shape[-1])
    pca_mean, pca_axes = pca2(flat)
    project = lambda p: (p - pca_mean) @ pca_axes.T  # noqa: E731
    meta = {
        "format": 1,
        "about": "Mindscape content/style VAE, exported by model/vae/export_web.py",
        "checkpoint": {
            "file": Path(checkpoint).name,
            "sha256": hashlib.sha256(Path(checkpoint).read_bytes()).hexdigest(),
            "params": sum(p.numel() for p in model.parameters()),
            "config": dict(model.cfg.__dict__),
        },
        "genres": list(bundle.genres),
        "audio": {
            "sample_rate": SAMPLE_RATE, "n_fft": N_FFT, "hop": HOP, "win": WIN, "n_mels": N_MELS,
            "target_rms_db": audio.TARGET_RMS_DB, "silence_db": -50, "max_seconds": 30,
        },
        "windows": {"size": CROP_FRAMES, "overlap": OVERLAP},
        "vocoder": {"name": "griffin-lim", "nnls_iterations": 80, "iterations": 64, "momentum": 0.99},
        "mean": rounded(bundle.mean),
        "std": rounded(bundle.std),
        "centroids": rounded(bundle.centroids),
        "examples": rounded(examples),
        "default_example": medoids(examples),
        "filterbank": sparse_filterbank(),
        "pca": {
            "mean": rounded(pca_mean),
            "axes": rounded(pca_axes),
            "examples": rounded(project(examples)),
            "centroids": rounded(project(bundle.centroids.float())),
        },
    }
    (out_dir / "vae_meta.json").write_text(json.dumps(meta, separators=(",", ":")))
    return bundle


@torch.no_grad()
def check(bundle, out_dir, batch=3):
    """Compare ONNX Runtime with PyTorch on random windows; returns the largest absolute errors."""
    import onnxruntime as ort

    out_dir = Path(out_dir)
    enc = ort.InferenceSession(str(out_dir / "encoder.onnx"), providers=["CPUExecutionProvider"])
    dec = ort.InferenceSession(str(out_dir / "decoder.onnx"), providers=["CPUExecutionProvider"])
    torch.manual_seed(0)
    x = torch.randn(batch, N_MELS, CROP_FRAMES)
    want = Encoder(bundle.model)(x)
    got = enc.run(None, {"mel": x.numpy()})
    errors = {name: float(np.abs(g - w.numpy()).max()) for name, g, w in zip(("content", "style", "logits"), got, want)}
    mel = Decoder(bundle.model)(want[0], want[1]).numpy()
    errors["decoder"] = float(np.abs(dec.run(None, {"content": got[0], "style": got[1]})[0] - mel).max())
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    bundle = export(args.checkpoint, args.out)
    errors = check(bundle, args.out)
    print("max |onnx - torch|:", {k: f"{v:.2e}" for k, v in errors.items()})
    if max(errors.values()) > 1e-4:
        raise SystemExit("ONNX export does not match PyTorch")
    for name in ("encoder.onnx", "decoder.onnx", "vae_meta.json"):
        print(f"{name}: {(Path(args.out) / name).stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
