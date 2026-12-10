import unittest

from vae import split


class GroupTest(unittest.TestCase):
    def test_same_composition_is_one_group(self):
        groups = split.group_pieces(["a", "a", "b"], [{1}, {2}, {3}])
        self.assertEqual(groups[0], groups[1])
        self.assertNotEqual(groups[0], groups[2])

    def test_overlapping_music_is_one_group(self):
        groups = split.group_pieces(list("abc"), [{1, 2, 3, 4}, {1, 2, 3, 9}, {7, 8}])
        self.assertEqual(groups[0], groups[1])
        self.assertNotEqual(groups[0], groups[2])


class AssignTest(unittest.TestCase):
    def setUp(self):
        self.groups = [i // 3 for i in range(120)]

    def test_group_never_crosses_splits(self):
        out = split.assign_splits(self.groups, seed=0)
        for g in set(self.groups):
            self.assertEqual(len({s for s, h in zip(out, self.groups) if h == g}), 1)

    def test_roughly_70_15_15(self):
        out = split.assign_splits(self.groups, seed=0)
        self.assertEqual([out.count(s) for s in ("train", "val", "test")], [84, 18, 18])

    def test_is_deterministic(self):
        self.assertEqual(split.assign_splits(self.groups, 4), split.assign_splits(self.groups, 4))


if __name__ == "__main__":
    unittest.main()
