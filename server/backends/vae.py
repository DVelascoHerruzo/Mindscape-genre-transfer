"""The VAE (model/vae) behind the adapter contract.

Same steps as `python -m vae.transfer`: trim and level, log-mel, Bundle.transfer toward one real
training piece's style (the genre's medoid example, as on the website), then BigVGAN if it has been
downloaded (`python -m vae.vocoder --download`) or Griffin-Lim.
"""

import os
import sys
from pathlib import Path

from .base import Backend, write_wav

ROOT = Path(__file__).resolve().parents[2]


class VAEBackend(Backend):
    id = "vae"

    def load(self):
        sys.path.insert(0, str(ROOT / "model"))
        import torch

        from vae import audio, vocoder  # noqa: F401
        from vae.export_web import medoids
        from vae.transfer import Bundle, pick_device

        checkpoint = Path(os.environ.get("MINDSCAPE_VAE_CKPT") or ROOT / self.settings.get("checkpoint", "model/runs/demo/best.pt"))
        if not checkpoint.exists() and not os.environ.get("MINDSCAPE_VAE_CKPT"):
            checkpoint = ROOT / "site/models/vae/best.pt"  # the copy the site publishes (same weights as the ONNX files)
        if not checkpoint.exists():
            self.reason = f"checkpoint not found ({checkpoint}); the website runs the VAE in the browser anyway"
            return
        self.device = pick_device()
        self.bundle = Bundle.load(checkpoint, self.device)
        self.examples = medoids(self.bundle.examples.float().cpu()) if self.bundle.examples is not None else None
        self.vocoder = vocoder.choose(self.settings.get("vocoder", "auto"))
        self.audio, self.vocoder_mod, self.torch = audio, vocoder, torch
        self.detail = f"vocoder: {self.vocoder}"
        self.ready = True

    def transform(self, input_path, out_dir, target, strength, preset, prompt, seed, progress):
        mix = float(self.param(preset, "style_mix")) if preset else float(strength)
        example = None
        if self.settings.get("style", "medoid") == "medoid" and self.examples is not None:
            example = self.examples[self.bundle.genres.index(target)]
        progress("Encoding", 0.1)
        wav = self.audio.trim_and_level(self.audio.read_audio(input_path, self.config["limits"]["max_seconds"]))
        mel = self.audio.log_mel(wav).to(self.device)
        progress("Transferring", 0.3)
        styled = self.bundle.transfer(mel, target, mix, example)
        progress("Vocoder", 0.6)
        out = self.vocoder_mod.mel_to_audio(styled, self.vocoder, self.device)
        return write_wav(Path(out_dir) / "output.wav", out.numpy(), self.audio.SAMPLE_RATE)
