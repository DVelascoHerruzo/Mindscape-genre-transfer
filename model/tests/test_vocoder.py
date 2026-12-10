import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import torch

from vae import audio, vocoder
from vae.config import HOP, SAMPLE_RATE


def chord(seconds=2.0):
    """Three notes with plucked envelopes: something with a clear spectrum to rebuild."""
    t = torch.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    wav = torch.zeros_like(t)
    for k, freq in enumerate((220.0, 277.18, 329.63)):
        start = 0.4 * k
        env = torch.where(t >= start, torch.exp(-3 * (t - start)), torch.zeros_like(t))
        for h in range(1, 6):
            wav += env * torch.sin(2 * math.pi * freq * h * t) / h
    return 0.2 * wav / wav.abs().max()


@unittest.skipUnless(vocoder.available(), "BigVGAN weights not downloaded (python -m vae.vocoder --download)")
class BigVGANTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mel = audio.log_mel(chord())

    def test_one_hop_of_audio_per_frame(self):
        wav = vocoder.mel_to_audio(self.mel, "bigvgan")
        self.assertEqual(wav.shape, (self.mel.shape[1] * HOP,))
        self.assertLessEqual(float(wav.abs().max()), 1.0)

    def test_our_mels_are_the_format_bigvgan_expects(self):
        """Matched mels come back close; the same mel shifted by 3 bands does not.

        (Not a quality test: Griffin-Lim matches the mel about as well, because its flaw is in
        the phase, which the mel does not record. Quality has to be judged by listening.)
        """
        def error(mel):
            again = audio.log_mel(vocoder.mel_to_audio(mel, "bigvgan"))
            n = min(again.shape[1], self.mel.shape[1])
            return float((again[:, :n] - self.mel[:, :n]).abs().mean())

        self.assertLess(error(self.mel), 0.35)
        self.assertGreater(error(torch.roll(self.mel, 3, 0)), 3 * error(self.mel))


class FallbackTest(unittest.TestCase):
    def test_auto_uses_griffin_lim_without_weights(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(vocoder, "MODEL_DIR", Path(tmp)):
            self.assertEqual(vocoder.choose("auto"), "griffin-lim")
            with self.assertRaisesRegex(FileNotFoundError, "--download"):
                vocoder.choose("bigvgan")

    def test_unknown_vocoder_is_rejected(self):
        with self.assertRaises(ValueError):
            vocoder.choose("wavenet")


if __name__ == "__main__":
    unittest.main()
