import math
import unittest

import torch

from vae import audio


def sine(hz, seconds=2.0, amp=0.3):
    return amp * torch.sin(2 * math.pi * hz * torch.arange(int(44100 * seconds)) / 44100)


class MelTest(unittest.TestCase):
    def test_shape_follows_bigvgan_framing(self):
        self.assertEqual(audio.log_mel(torch.zeros(512 * 100)).shape, (128, 100))

    def test_silence_hits_bigvgan_log_floor(self):
        mel = audio.log_mel(torch.zeros(512 * 20))
        self.assertTrue(torch.allclose(mel, torch.full_like(mel, math.log(1e-5)), atol=0.2))

    def test_higher_tone_lands_in_higher_band(self):
        low, high = [audio.log_mel(sine(f)).mean(1).argmax() for f in (220, 3000)]
        self.assertLess(low, high)

    def test_inversion_keeps_the_pitch(self):
        wav = audio.mel_to_audio(audio.log_mel(sine(440)), iterations=16)
        peak = torch.fft.rfft(wav).abs().argmax().item() * 44100 / len(wav)
        self.assertAlmostEqual(peak, 440, delta=25)


class LevelTest(unittest.TestCase):
    def test_trims_silence_and_sets_rms(self):
        gap = torch.zeros(44100)
        out = audio.trim_and_level(torch.cat([gap, sine(440, 2, 0.01), gap]))
        self.assertAlmostEqual(len(out) / 44100, 2, delta=0.2)
        self.assertAlmostEqual(20 * math.log10(out.pow(2).mean().sqrt()), -23, delta=0.5)

    def test_rejects_silence(self):
        with self.assertRaises(ValueError):
            audio.trim_and_level(torch.zeros(44100))


class ChromaTest(unittest.TestCase):
    def test_a440_is_pitch_class_a(self):
        self.assertEqual(int(audio.chroma(sine(440)).mean(1).argmax()), 9)

    def test_octave_matches_better_than_tritone(self):
        a = sine(440)
        self.assertGreater(audio.chroma_similarity(a, sine(880)), audio.chroma_similarity(a, sine(622.25)) + 0.5)


if __name__ == "__main__":
    unittest.main()
