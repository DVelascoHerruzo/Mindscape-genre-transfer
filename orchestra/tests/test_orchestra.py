"""Tests for the important parts. Run them with:  pytest"""
import shutil

import numpy as np
import pytest

from orchestra import compose, play
from orchestra.data import BAR, CHORD, CHORDS, CHUNK, ID, MAX_LEN, VOCAB, WORK, chord_of, decode, encode, in_chord, tune_of
from orchestra.listen import Song, lead_of, one_voice, transcribe
from orchestra.train import load, write

C, A_MINOR, SILENCE = CHORDS.index("C"), CHORDS.index("Am"), CHORDS.index("N")
EXAMPLE = {"before": [(24, "strings", 60, 8)],
           "tune": [(0, "tune", 72, 4), (16, "tune", 76, 8)],
           "orchestra": [(0, "strings", 60, 16), (0, "winds", 72, 4), (16, "brass", 55, 8)],
           "chords": [C, C, A_MINOR, A_MINOR]}

needs_model = pytest.mark.skipif(not (WORK / "model.pt").exists(), reason="run `orchestra train` first")
needs_fluidsynth = pytest.mark.skipif(not shutil.which("fluidsynth"), reason="FluidSynth is not installed")


# ---------- data: what the model learns from ----------

def test_tune_is_the_top_line():
    assert tune_of([(0, "strings", 60, 4), (0, "winds", 72, 4), (4, "strings", 64, 4)]) == [(0, "tune", 72, 4), (4, "tune", 64, 4)]


def test_lower_notes_under_a_held_tune_note_are_ignored():
    assert tune_of([(0, "winds", 72, 8), (4, "strings", 60, 4)]) == [(0, "tune", 72, 8)]


@pytest.mark.parametrize("names, chord", [([0, 4, 7], C), ([9, 0, 4], A_MINOR), ([], SILENCE)])
def test_chords_are_recognised(names, chord):
    weights = np.zeros(12)
    weights[names] = 1
    assert chord_of(weights) == chord


def test_notes_survive_the_trip_through_words():
    _, target = encode(EXAMPLE)
    assert decode(target) == EXAMPLE["orchestra"]


def test_transposing_moves_notes_and_chords_together():
    reads, writes = encode(EXAMPLE, shift=2)
    chords = [VOCAB[i] for i in reads if VOCAB[i] in CHORDS]
    assert chords == ["D", "D", "Bm", "Bm"]
    assert decode(writes) == [(s, f, p + 2, d) for s, f, p, d in EXAMPLE["orchestra"]]


def test_malformed_words_are_skipped():
    assert decode([ID["strings60"], ID["BAR"], ID["winds72"], ID["pos4"], ID["END"]]) == []


def test_the_model_sees_what_it_wrote_before():
    """Each 2-bar block is written knowing the block just before it."""
    seen = []
    def fake_write(model, ids, versions):
        seen.append([VOCAB[i] for i in ids])
        return [[(0, "strings", 60 + len(seen), 4)]]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(compose, "write", fake_write)
        compose.colour(None, Song([], [], [C] * 8, 2 * CHUNK, 100, 0))
    assert "strings61" not in seen[0] and "strings61" in seen[1]


# ---------- the orchestra ----------

def test_the_version_most_like_the_band_is_kept(monkeypatch):
    band = [(s, 60, 4, 0.8) for s in range(0, CHUNK, 4)]  # the band plays C on every beat
    same, other = [(s, "strings", 72, 4) for s in range(0, CHUNK, 4)], [(2, "strings", 67, 1)]
    monkeypatch.setattr(compose, "write", lambda model, ids, versions: [other, same, []])
    assert compose.colour(None, Song([], band, [C] * 4, CHUNK, 100, 0)) == same


def test_the_harp_plays_clear_band_notes_in_the_chord_once():
    band = [(0, 48, 4, 0.8), (0, 48, 2, 0.8), (4, 49, 4, 0.8), (8, 52, 4, 0.1)]  # good, again, not in C major, too faint
    assert compose.harp(Song([], band, [C] * 4, CHUNK, 100, 0)) == [(0, 48, 4, 0.8)]


def test_held_chords_fit_the_chord_and_silence_stays_silent():
    notes = compose.held_chords([C, A_MINOR, SILENCE])
    assert all(in_chord(p, [C, A_MINOR, SILENCE][s // CHORD]) for s, _, p, _ in notes)
    assert max(s + d for s, _, _, d in notes) <= 2 * CHORD + 1


def test_strings_do_not_let_go_when_the_chord_stays():
    """4 times the same chord = 4 long notes (3 + bass), not 16 short ones with small pauses between them."""
    notes = compose.held_chords([C] * 4)
    assert len(notes) == 4
    assert all(d >= 4 * CHORD for *_, d in notes)


def test_flutes_never_go_too_high():
    assert compose.not_too_high((0, "winds", 101, 4)) == (0, "winds", 77, 4)  # 2 octaves down, still the same note name
    assert compose.not_too_high((0, "winds", 79, 4)) == (0, "winds", 79, 4)   # already fine: not touched


def test_a_note_repeated_by_the_model_is_played_once():
    assert play.no_repeats([(0, "brass", 75, 4)] * 218) == [(0, "brass", 75, 4)]


def test_a_note_stops_before_it_is_played_again():
    assert play.no_repeats([(0, "strings", 60, 8), (4, "strings", 60, 8)]) == [(0, "strings", 60, 4), (4, "strings", 60, 8)]


def test_the_lead_is_louder_than_the_rest():
    midi = play.to_midi([(0, "chords", 60, 4), (0, "strings", 64, 4)], bpm=120, lead=[(0, 76, 4, 0.2)])  # even a quiet singer
    loudness = {note.pitch: note.velocity for track in midi.instruments for note in track.notes}
    assert loudness[76] > loudness[60] > loudness[64]


# ---------- the singer ----------

def test_overtones_and_backing_voices_are_ignored():
    singer, overtone, backing = (0, 4, 60, 0.8), (0, 4, 72, 0.3), (0, 4, 67, 0.4)
    assert one_voice([overtone, singer, backing]) == [singer]


def test_a_real_leap_is_kept():
    low, high = (0, 4, 60, 0.8), (4, 8, 72, 0.5)  # one after the other: the singer really jumped
    assert one_voice([low, high]) == [low, high]


def test_the_model_reads_the_singing_on_the_grid():
    song = Song([(0.2, 72, 3.7, 0.5), (4.4, 74, 40, 0.5)], [], [C] * 4, CHUNK, 100, 0)
    assert song.melody == [(0, "tune", 72, 4), (4, "tune", 74, BAR)]


# ---------- the real model and the real sound ----------

@needs_model
def test_trained_model_writes_playable_notes():
    [notes] = write(load(), encode(EXAMPLE)[0])
    assert notes
    assert all(0 <= s < CHUNK and 0 <= p < 128 and 1 <= d <= BAR for s, _, p, d in notes)


@needs_model
def test_model_refuses_a_tune_that_is_too_long():
    assert write(load(), [ID["BAR"]] * MAX_LEN) == [[]]


@needs_fluidsynth
def test_a_known_melody_is_heard_back(monkeypatch):
    """Play 4 notes, then listen to the recording: we should hear the same 4 note names."""
    monkeypatch.setattr(play, "FLUTE", 68)  # an oboe: the flute's vibrato makes the detector split long notes
    monkeypatch.setattr(play, "HALL", ["-o", "synth.reverb.active=0"])  # a separated voice is dry, not in a concert hall
    lead = [(0, 72, 8, 0.5), (8, 76, 8, 0.5), (16, 79, 8, 0.5), (24, 74, 8, 0.5)]
    audio, sr = play.synth(play.to_midi([], 100, lead))
    grid = np.arange(CHUNK + 1) * 60 / 100 / 4
    heard = Song(lead_of(transcribe(audio.mean(1), sr, grid), CHUNK), [], [], CHUNK, 100, 0).melody
    assert [(s, p % 12) for s, _, p, _ in heard] == [(s, p % 12) for s, p, _, _ in lead]
