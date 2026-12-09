import unittest

from vae import midi, prepare


class PrepareTest(unittest.TestCase):
    def test_only_training_pieces_are_augmented(self):
        for genre in ("classical", "pop"):
            for name in ("val", "test"):
                self.assertEqual(prepare.shifts_for(genre, name, 3), [0])

    def test_both_genres_use_the_same_key_shifts(self):
        pop = set(prepare.shifts_for("pop", "train", 0))
        classical = {s for i in range(10) for s in prepare.shifts_for("classical", "train", i)}
        self.assertEqual(pop, classical)

    def test_training_pairs_draw_different_donors_per_key_shift(self):
        keys = {prepare.donor_key(0, "pop_x", shift, "train", "classical") for shift in prepare.SHIFTS}
        self.assertEqual(len(keys), len(prepare.SHIFTS))

    def test_held_out_references_are_unchanged_by_pairing(self):
        self.assertEqual(prepare.donor_key(0, "pop_x", 0, "val", "classical"), "0:pop_x:classical")

    def test_training_gets_fewer_donors_than_evaluation(self):
        self.assertLess(prepare.donor_count("train"), prepare.donor_count("val"))

    def test_musical_duplicates_are_dropped(self):
        a = midi.Score([midi.Note(0, 1, 60, 0, False, 0)])
        same = midi.Score([midi.Note(0.01, 1.2, 60, 7, False, 0)])
        other = midi.Score([midi.Note(0, 1, 61, 0, False, 0)])
        self.assertEqual(prepare.unique_indices([a, same, other]), [0, 2])


class ReferenceTest(unittest.TestCase):
    """References borrow the whole instrument line-up of a real piece of the target genre."""

    def setUp(self):
        def piece(*parts):
            return midi.Score([midi.Note(0, 1, pitch, prog, False, 0) for pitch, prog in parts])

        self.piano = piece((40, 0), (70, 0))
        self.quartet = piece((45, 42), (60, 41), (76, 40))
        self.winds = piece((50, 70), (75, 73))
        self.piece = piece

    def test_each_note_takes_the_donor_instrument_playing_nearest_that_pitch(self):
        out = prepare.restyle(self.piece((43, 87), (62, 87), (80, 87)), self.quartet, keep_drums=False)
        self.assertEqual([n.program for n in out.notes], [42, 41, 40])

    def test_notes_and_timing_are_untouched(self):
        source = midi.Score([midi.Note(0.3, 0.9, 64, 81, False, 5)])
        note, = prepare.restyle(source, self.quartet, keep_drums=False).notes
        self.assertEqual((note.start, note.end, note.pitch, note.step), (0.3, 0.9, 64, 5))

    def test_drums_follow_keep_flag(self):
        score = midi.Score([midi.Note(0, 1, 36, 0, True, 0)])
        self.assertEqual(prepare.restyle(score, self.piano, keep_drums=False).notes, [])
        self.assertEqual(prepare.restyle(score, self.piano, keep_drums=True).notes, score.notes)

    def test_donors_have_distinct_lineups_even_if_one_dominates(self):
        donors = prepare.pick_donors([self.piano] * 20 + [self.quartet, self.winds], "piece", count=3)
        lineups = {frozenset(n.program for n in d.notes) for d in donors}
        self.assertEqual(lineups, {frozenset({0}), frozenset({40, 41, 42}), frozenset({70, 73})})

    def test_donor_choice_is_repeatable(self):
        pool = [self.piano, self.quartet, self.winds]
        self.assertEqual(prepare.pick_donors(pool, "x", 2), prepare.pick_donors(pool, "x", 2))

    def test_genre_has_drums_only_if_most_pieces_do(self):
        drums = midi.Score([midi.Note(0, 1, 36, 0, True, 0)])
        self.assertTrue(prepare.mostly_has_drums([drums, drums, self.piano]))
        self.assertFalse(prepare.mostly_has_drums([drums, self.piano, self.piano]))


if __name__ == "__main__":
    unittest.main()
