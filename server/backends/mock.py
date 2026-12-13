"""A stand-in for a GPU model, for testing the site and the server without a GPU.

It returns the upload with a genre-shaped EQ: clearly different, clearly not a real transfer.
/health marks it as a mock so the site can say so.
"""

from pathlib import Path

import numpy as np

from .base import Backend, read_mono, write_wav

SHAPES = {  # (low-pass Hz, gain) per target genre
    "classical": (3000, 1.0),
    "jazz": (5000, 1.0),
    "metal": (9000, 1.6),
    "pop": (12000, 1.2),
}


class MockBackend(Backend):
    def __init__(self, model_id, settings, config):
        super().__init__(settings, config)
        self.id = model_id

    def load(self):
        self.device = "cpu"
        self.detail = "mock backend: an EQ'd copy of the upload, for testing only"
        self.ready = True

    def transform(self, input_path, out_dir, target, strength, preset, prompt, seed, progress):
        from scipy.signal import butter, sosfilt

        rate = 32000
        progress("Generating", 0.2)
        wav = read_mono(input_path, rate, self.config["limits"]["max_seconds"])
        cutoff, gain = SHAPES.get(target, (8000, 1.0))
        sos = butter(4, cutoff, btype="low", fs=rate, output="sos")
        mixed = (1 - strength) * wav + strength * np.tanh(gain * sosfilt(sos, wav))
        progress("Generating", 0.9)
        return write_wav(Path(out_dir) / "output.wav", mixed, rate)
