import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import torch

from vae import dataset


class DatasetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        items = []
        # deliberately lopsided: 9 classical clips, 1 pop clip, plus one test-only outlier
        specs = [("classical", "train", 1.0)] * 9 + [("pop", "train", 3.0), ("pop", "test", 99.0)]
        for i, (genre, name, value) in enumerate(specs):
            np.save(root / f"{i}.npy", np.full((128, 400), value, dtype="float16"))
            items.append({"mel": f"{i}.npy", "genre": genre, "split": name, "frames": 400, "id": str(i)})
        (root / "manifest.json").write_text(json.dumps({"genres": ["classical", "pop"], "items": items}))
        self.root = root

    def tearDown(self):
        self.tmp.cleanup()

    def test_batches_are_genre_balanced(self):
        _, y = dataset.MelDataset(self.root, "train").batch(10, 256, np.random.default_rng(0))
        self.assertEqual(int(y.sum()), 5)

    def test_batches_have_requested_crop(self):
        x, _ = dataset.MelDataset(self.root, "train").batch(4, 128, np.random.default_rng(0))
        self.assertEqual(x.shape, (4, 128, 128))

    def test_split_excludes_other_splits(self):
        x, _ = dataset.MelDataset(self.root, "train").batch(16, 64, np.random.default_rng(0))
        self.assertLess(float(x.max()), 4)

    def test_stats_weight_genres_equally(self):
        mean, std = dataset.MelDataset(self.root, "train").stats()
        self.assertAlmostEqual(float(mean[0]), 2.0)
        self.assertAlmostEqual(float(std[0]), 1.0)


class PairedBatchTest(unittest.TestCase):
    """A training pair: a clip, and the same notes on the other genre's instruments."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        ramp = np.tile(np.arange(400, dtype="float16"), (128, 1))  # value = frame number
        np.save(root / "c.npy", ramp)
        np.save(root / "c_to_pop.npy", ramp + 1000)
        np.save(root / "p.npy", ramp + 5000)
        items = [
            {"mel": "c.npy", "genre": "classical", "split": "train", "frames": 400, "id": "c",
             "references": {"pop": ["c_to_pop.npy"]}},
            {"mel": "p.npy", "genre": "pop", "split": "train", "frames": 400, "id": "p", "references": {}},
        ]
        (root / "manifest.json").write_text(json.dumps({"genres": ["classical", "pop"], "items": items}))
        self.data = dataset.MelDataset(root, "train", pairs=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_pair_is_the_same_moment_of_the_restyled_version(self):
        x, target, genre = self.data.paired_batch(8, 64, np.random.default_rng(0), rate=1.0)
        self.assertTrue(torch.equal(target[0::2], x[0::2] + 1000))  # same window, other instruments
        self.assertEqual(genre[0::2].tolist(), [1] * 4)  # labelled with the genre it now sounds like

    def test_clips_without_pairs_target_themselves(self):
        x, target, genre = self.data.paired_batch(8, 64, np.random.default_rng(0), rate=1.0)
        self.assertTrue(torch.equal(target[1::2], x[1::2]))
        self.assertEqual(genre[1::2].tolist(), [1] * 4)

    def test_rate_zero_is_plain_reconstruction(self):
        x, target, genre = self.data.paired_batch(8, 64, np.random.default_rng(0), rate=0.0)
        self.assertTrue(torch.equal(target, x))
        self.assertEqual(genre.tolist(), [0, 1] * 4)


if __name__ == "__main__":
    unittest.main()
