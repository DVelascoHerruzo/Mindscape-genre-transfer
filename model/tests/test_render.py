import os
import sys
import unittest
from unittest import mock

import torch

from vae import midi, render


class EventTest(unittest.TestCase):
    def test_velocity_is_constant_and_programs_get_own_channels(self):
        score = midi.Score([midi.Note(0, 1, 60, 0, False, 0), midi.Note(0, 1, 64, 40, False, 0)])
        ons = [e for e in render.midi_events(score) if e[1] & 0xF0 == 0x90]
        self.assertEqual({e[3] for e in ons}, {render.VELOCITY})
        self.assertEqual(len({e[1] for e in ons}), 2)

    def test_drums_use_channel_ten(self):
        events = render.midi_events(midi.Score([midi.Note(0, 1, 36, 0, True, 0)]))
        self.assertIn(0x99, [e[1] for e in events])

    def test_melodic_parts_never_use_channel_ten(self):
        score = midi.Score([midi.Note(0, 1, 60, p, False, 0) for p in range(15)])
        self.assertNotIn(0x99, [e[1] for e in render.midi_events(score)])

    def test_note_off_precedes_repeated_note_on(self):
        score = midi.Score([midi.Note(0, 1, 60, 0, False, 0), midi.Note(1, 2, 60, 0, False, 4)])
        at_one = [e[1] & 0xF0 for e in render.midi_events(score) if e[0] == 44100]
        self.assertEqual(at_one, [0x80, 0x90])


class MidiFileTest(unittest.TestCase):
    def test_written_file_reads_back_the_same(self):
        score = midi.Score([midi.Note(0.25, 1.0, 60, 40, False, 0), midi.Note(1.5, 2.0, 36, 0, True, 0)])
        back = midi.parse_midi(render.midi_file(score, 3 * 44100)).notes
        for got, want in zip(back, score.notes, strict=True):
            self.assertAlmostEqual(got.start, want.start, places=4)
            self.assertAlmostEqual(got.end, want.end, places=4)
            self.assertEqual((got.pitch, got.drum), (want.pitch, want.drum))
        self.assertEqual(back[0].program, 40)


class FindSynthTest(unittest.TestCase):
    def test_environment_variable_wins(self):
        with mock.patch.dict(os.environ, {"FLUIDSYNTH": sys.executable}):
            self.assertEqual(render.find_fluidsynth(), sys.executable)

    def test_missing_synth_explains_how_to_install(self):
        with mock.patch.dict(os.environ, {"FLUIDSYNTH": "/no/such/fluidsynth"}):
            with self.assertRaisesRegex(RuntimeError, "conda create"):
                render.find_fluidsynth()


class SynthTest(unittest.TestCase):
    def setUp(self):
        try:
            render.find_fluidsynth()
        except RuntimeError:
            self.skipTest("FluidSynth is not installed")
        if not render.SOUNDFONT.exists():
            self.skipTest("soundfont not downloaded; run python -m vae.prepare")

    def test_note_is_audible_at_the_requested_time(self):
        wav = render.render(midi.Score([midi.Note(1.0, 1.5, 69, 0, False, 0)]))
        self.assertLess(wav[:43000].abs().max(), 1e-3)
        self.assertGreater(wav[44100:66150].abs().max(), 1e-2)

    def test_length_is_exact(self):
        wav = render.render(midi.Score([midi.Note(0, 1, 60, 0, False, 0)]))
        self.assertEqual(len(wav), int((1 + render.TAIL_SECONDS) * 44100))

    def test_program_changes_timbre(self):
        a, b = [render.render(midi.Score([midi.Note(0, 1, 60, p, False, 0)])) for p in (0, 81)]
        self.assertGreater(torch.mean((a - b).abs()), 1e-3)

    def test_is_deterministic(self):
        score = midi.Score([midi.Note(0, 1, 60, 48, False, 0)])
        self.assertTrue(torch.equal(render.render(score), render.render(score)))


if __name__ == "__main__":
    unittest.main()
