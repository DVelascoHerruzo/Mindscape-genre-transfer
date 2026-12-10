import tempfile
import unittest
from pathlib import Path

import torch

from vae import baselines, networks, transfer


class StrengthTest(unittest.TestCase):
    def test_interpolates_from_source_to_target(self):
        z, target = torch.tensor([[-2.0, 1.0]]), torch.tensor([2.0, 3.0])
        for strength, want in ((0, [-2, 1]), (0.5, [0, 2]), (1, [2, 3])):
            self.assertEqual(transfer.move_style(z, target, strength).tolist(), [want])


class WindowTest(unittest.TestCase):
    def test_identity_survives_crossfading_at_any_length(self):
        for frames in (40, 256, 257, 700):
            mel = torch.randn(128, frames)
            out = transfer.in_windows(lambda x: x, mel, size=256, overlap=32)
            self.assertEqual(out.shape, mel.shape)
            self.assertTrue(torch.allclose(out, mel, atol=1e-5))


class CheckpointTest(unittest.TestCase):
    def test_reload_gives_identical_transfer(self):
        torch.manual_seed(0)
        cfg = networks.ModelConfig(width=24, content_dim=6, style_dim=5, blocks=1)
        bundle = transfer.Bundle(networks.StyleVAE(cfg).eval(), torch.zeros(128), torch.ones(128), torch.randn(2, 5))
        mel = torch.randn(128, 300)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "m.pt"
            bundle.save(path)
            again = transfer.Bundle.load(path, "cpu")
        self.assertTrue(torch.allclose(bundle.transfer(mel, "pop", 0.7), again.transfer(mel, "pop", 0.7)))

    def test_unknown_genre_is_rejected(self):
        cfg = networks.ModelConfig(width=24, content_dim=6, style_dim=5, blocks=1)
        bundle = transfer.Bundle(networks.StyleVAE(cfg).eval(), torch.zeros(128), torch.ones(128), torch.randn(2, 5))
        with self.assertRaises(ValueError):
            bundle.transfer(torch.randn(128, 64), "polka", 1.0)


class ExampleStyleTest(unittest.TestCase):
    """Target style taken from one real training piece instead of the genre average."""

    def setUp(self):
        torch.manual_seed(0)
        cfg = networks.ModelConfig(width=24, content_dim=6, style_dim=5, blocks=1)
        centroids = torch.randn(2, 5)
        examples = torch.randn(2, 3, 5)
        examples[1, 0] = centroids[1]
        self.bundle = transfer.Bundle(networks.StyleVAE(cfg).eval(), torch.zeros(128), torch.ones(128),
                                      centroids, examples=examples)
        self.mel = torch.randn(128, 100)

    def test_example_replaces_the_average_as_target(self):
        same = self.bundle.transfer(self.mel, "pop", 1.0, example=0)  # example 0 equals the average here
        other = self.bundle.transfer(self.mel, "pop", 1.0, example=1)
        average = self.bundle.transfer(self.mel, "pop", 1.0)
        self.assertTrue(torch.allclose(same, average, atol=1e-5))
        self.assertFalse(torch.allclose(other, average, atol=1e-3))

    def test_examples_survive_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.bundle.save(Path(tmp) / "m.pt")
            again = transfer.Bundle.load(Path(tmp) / "m.pt", "cpu")
        self.assertTrue(torch.equal(again.examples, self.bundle.examples))

    def test_checkpoint_without_examples_says_how_to_add_them(self):
        bundle = transfer.Bundle(self.bundle.model, torch.zeros(128), torch.ones(128), torch.randn(2, 5))
        with self.assertRaisesRegex(ValueError, "add-examples"):
            bundle.transfer(self.mel, "pop", 1.0, example=0)


class EqBaselineTest(unittest.TestCase):
    def test_full_strength_matches_target_statistics(self):
        mean, std = torch.arange(128.0), torch.full((128,), 2.0)
        out = baselines.eq_match(torch.randn(128, 500), mean, std, 1.0)
        self.assertTrue(torch.allclose(out.mean(1), mean, atol=1e-3))
        self.assertTrue(torch.allclose(out.std(1), std, atol=1e-3))

    def test_zero_strength_is_identity(self):
        mel = torch.randn(128, 50)
        self.assertTrue(torch.allclose(baselines.eq_match(mel, torch.ones(128), torch.ones(128), 0.0), mel))


if __name__ == "__main__":
    unittest.main()
