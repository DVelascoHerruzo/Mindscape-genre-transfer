import unittest

from tests.helpers import midi_bytes, tempo
from vae import midi


class ParseMidiTest(unittest.TestCase):
    def test_tempo_changes_set_note_times(self):
        data = midi_bytes(
            [(0, tempo(500000)), (480, tempo(1000000))],
            [(0, b"\x90\x3c\x50"), (960, b"\x80\x3c\x00")],
        )
        note, = midi.parse_midi(data).notes
        self.assertAlmostEqual(note.start, 0.0)
        self.assertAlmostEqual(note.end, 1.5)

    def test_program_in_another_track_applies_to_channel(self):
        data = midi_bytes([(0, b"\xc2\x28")], [(0, b"\x92\x40\x50"), (480, b"\x82\x40\x00")])
        self.assertEqual(midi.parse_midi(data).notes[0].program, 40)

    def test_running_status_and_zero_velocity_note_off(self):
        data = midi_bytes([(0, b"\x90\x3c\x50"), (480, b"\x3c\x00")])
        self.assertAlmostEqual(midi.parse_midi(data).notes[0].end, 0.5)

    def test_tenth_channel_is_drums(self):
        data = midi_bytes([(0, b"\x99\x24\x50"), (10, b"\x89\x24\x00")])
        self.assertTrue(midi.parse_midi(data).notes[0].drum)

    def test_rejects_non_midi(self):
        with self.assertRaises(ValueError):
            midi.parse_midi(b"not midi at all")


class EditTest(unittest.TestCase):
    def setUp(self):
        self.score = midi.Score([
            midi.Note(0, 1, 60, 0, False, 0),
            midi.Note(2, 3, 36, 0, True, 8),
            midi.Note(5, 9, 64, 0, False, 20),
        ])

    def test_transpose_leaves_drums_alone(self):
        self.assertEqual([n.pitch for n in midi.transpose(self.score, 3).notes], [63, 36, 67])

    def test_excerpt_rebases_and_clips(self):
        cut = midi.excerpt(self.score, start=2, seconds=4)
        self.assertEqual([(n.start, n.end) for n in cut.notes], [(0, 1), (3, 4)])

    def test_shingles_ignore_transposition(self):
        self.assertEqual(midi.shingles(self.score), midi.shingles(midi.transpose(self.score, 5)))


if __name__ == "__main__":
    unittest.main()
