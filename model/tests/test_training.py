import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import torch

from vae import dataset, evaluate, probe, train, transfer


def pattern(genre, rng):
    """Classical: held notes in bands. Pop: a hit across all bands every 16 frames."""
    mel = 0.3 * rng.normal(size=(128, 300))
    if genre == "classical":
        for start in range(0, 300, 50):
            band = rng.integers(0, 120)
            mel[band : band + 6, start : start + 50] += 4.0
    else:
        mel[:, rng.integers(0, 16) :: 16] += 4.0
    return mel + (-2.0 if genre == "classical" else 2.0)  # plus a tone-colour difference


def fake_data(root):
    rng, items = np.random.default_rng(0), []
    for genre in ("classical", "pop"):
        for name in ("train", "val"):
            file, other = f"{genre}_{name}.npy", "pop" if genre == "classical" else "classical"
            mel = pattern(genre, rng)
            np.save(root / file, mel.astype("float16"))
            np.save(root / f"ref_{file}", (mel + (2.0 if other == "pop" else -2.0)).astype("float16"))
            items.append({"mel": file, "genre": genre, "split": name, "frames": 300, "id": file,
                          "references": {other: [f"ref_{file}"]}})
    (root / "manifest.json").write_text(json.dumps({"genres": ["classical", "pop"], "items": items}))


class TrainTest(unittest.TestCase):
    def test_run_writes_usable_checkpoints_and_a_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_data(root)
            cfg = train.TrainConfig(steps=4, batch=4, crop=64, eval_every=2, warmup=2, width=24, blocks=1)
            train.run(cfg, root, root / "run", "cpu", log=lambda *_: None)
            rows = (root / "run" / "log.jsonl").read_text().splitlines()
            self.assertEqual([json.loads(r)["step"] for r in rows], [2, 4])
            for name in ("best.pt", "last.pt"):
                bundle = transfer.Bundle.load(root / "run" / name, "cpu")
                self.assertEqual(bundle.transfer(torch.randn(128, 100), "pop", 1.0).shape, (128, 100))
                self.assertEqual(bundle.transfer(torch.randn(128, 100), "pop", 1.0, example=0).shape, (128, 100))

    def test_examples_come_from_distinct_training_pieces(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_data(root)
            data = dataset.MelDataset(root, "train")
            chosen = train.example_pieces(data, count=3, seed=0)
            self.assertEqual([len(c) for c in chosen], [1, 1])  # only one piece per genre exists
            for genre, members in enumerate(chosen):
                self.assertTrue(all(data.items[n]["genre"] == data.genres[genre] for n in members))


    def test_paired_run_trains_and_records_the_pair_rate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_data(root)
            cfg = train.TrainConfig(steps=2, batch=4, crop=64, eval_every=2, warmup=1, width=24, blocks=1, pair=0.5)
            train.run(cfg, root, root / "run", "cpu", log=lambda *_: None)
            self.assertEqual(json.loads((root / "run" / "config.json").read_text())["pair"], 0.5)
            self.assertTrue((root / "run" / "best.pt").exists())


class ProbeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_data(root)
            cls.model, cls.accuracy = probe.fit(root, "cpu", steps=120, batch=12)
        cls.pop = torch.from_numpy(pattern("pop", np.random.default_rng(5))).float()

    def test_learns_genres_from_musical_patterns(self):
        self.assertGreater(self.accuracy, 0.9)
        self.assertGreater(float(probe.genre_probs(self.model, self.pop)[1]), 0.5)

    def test_static_tone_colour_cannot_change_the_verdict(self):
        eq = 3 * torch.randn(128, 1)
        before, after = [probe.genre_probs(self.model, x) for x in (self.pop, self.pop + eq)]
        self.assertTrue(torch.allclose(before, after, atol=1e-3))

    def test_noise_is_neither_genre(self):
        torch.manual_seed(0)
        for colour in (-2.0, 2.0):
            probs = probe.genre_probs(self.model, colour + torch.randn(128, 300))
            self.assertLess(float(probs[:2].max()), 0.3)


class DegradeTest(unittest.TestCase):
    def test_blurs_and_flattens_but_keeps_the_overall_level(self):
        x = torch.randn(3, 128, 64)
        y = probe.degrade(x, torch.Generator().manual_seed(0))
        self.assertEqual(y.shape, x.shape)
        self.assertTrue(torch.allclose(y.mean((1, 2)), x.mean((1, 2)), atol=0.02))
        self.assertLess(float(y.std()), float(x.std()))

    def test_smoothing_keeps_a_constant_signal(self):
        x = torch.full((128, 40), 2.5)
        for dim in (0, 1):
            self.assertTrue(torch.allclose(probe.smooth(x, 2.0, dim), x))


class SummaryTest(unittest.TestCase):
    def test_averages_per_direction_and_method_ignoring_nan(self):
        base = {"direction": "classical->pop", "method": "vae"}
        rows = [dict(base, chroma=0.2, probe=1.0), dict(base, chroma=float("nan"), probe=0.0)]
        out, = evaluate.summarise(rows)
        self.assertEqual((out["n"], out["chroma"], out["probe"]), (2, 0.2, 0.5))


class MetricTest(unittest.TestCase):
    def test_error_is_to_the_nearest_valid_reference(self):
        refs = [torch.zeros(128, 20), torch.ones(128, 20)]
        self.assertAlmostEqual(evaluate.nearest_error(torch.full((128, 20), 0.75), refs), 0.25)

    def test_length_mismatch_uses_the_overlap(self):
        self.assertEqual(evaluate.nearest_error(torch.zeros(128, 30), [torch.zeros(128, 20)]), 0.0)

    def test_paired_difference_detects_a_consistent_gain(self):
        rows = []
        for i in range(10):
            for method, value in (("vae", 0.8 + i / 1000), ("eq", 0.2)):
                rows.append({"id": str(i), "direction": "d", "method": method, "probe": value})
        mean, low, high = evaluate.paired_difference(rows, "d", "vae", "eq", "probe")
        self.assertAlmostEqual(mean, 0.6045, places=3)
        self.assertGreater(low, 0.59)
        self.assertLess(high, 0.62)


if __name__ == "__main__":
    unittest.main()
