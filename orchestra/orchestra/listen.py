"""STEP 4a · LISTEN: a song (mp3) -> its sung melody, its chords and what its band plays.

    Demucs        separates the singer from the band
    Basic Pitch   turns the singing and the band into notes; for the singer, we keep the loudest voice, without overtones
    librosa       finds the beats (our grid of 16th notes) and which note names the band plays (one chord per bar)
"""
import contextlib
import io
import random
import tempfile
from typing import NamedTuple

import librosa
import numpy as np
import soundfile
import torch
from basic_pitch.inference import predict
from demucs.api import Separator

from .data import BAR, CHORD, CHUNK, chord_of

SR = 22050
MELODY_MIDDLE = 76  # where tunes sit in the training music; the melody is moved by whole octaves to match


OVERTONES = (12, 19, 24, 28, 31)  # a voice also contains these fainter notes, this many semitones higher


class Song(NamedTuple):
    lead: list         # the singing as it was sung: (start, pitch, length, loudness 0-1), in 16th notes but not rounded
    band: list         # what the other instruments play: (step, pitch, length, loudness), on the grid
    chords: list       # one chord every 2 beats
    steps: int         # length of the song in 16th notes
    bpm: float
    first_beat: float  # seconds before the music starts

    @property
    def melody(self):
        """The lead on the grid, as the model reads it: (step, "tune", pitch, length)."""
        notes = {round(s): (round(s), "tune", p, min(BAR, max(1, round(d)))) for s, p, d, _ in self.lead if round(s) < self.steps}
        return [notes[s] for s in sorted(notes)]


def one_voice(heard):
    """Every note heard (start, end, pitch, loudness) -> the singer only: one note at a time, the loudest, without overtones."""
    together = lambda a, b: min(a[1], b[1]) - max(a[0], b[0]) > 0.5 * (a[1] - a[0])  # b sounds during most of a
    voice = []
    for note in sorted(heard, key=lambda n: -n[3]):
        overtone = any(note[2] - low[2] in OVERTONES and together(note, low) for low in heard)
        if not overtone and not any(together(note, louder) for louder in voice):
            voice.append(note)
    voice.sort()
    ends = [start for start, *_ in voice[1:]] + [float("inf")]
    return [(start, min(end, nxt), p, loud) for (start, end, p, loud), nxt in zip(voice, ends) if nxt > start]


def transcribe(audio, sr, grid):
    """Sound -> every note heard: (start, end, pitch, loudness), with times in 16th notes, not rounded."""
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
        soundfile.write(f"{tmp}/audio.wav", audio, sr)
        _, _, heard = predict(f"{tmp}/audio.wav")
    step = lambda seconds: float(np.interp(seconds, grid, np.arange(len(grid))))
    return [(step(start), step(end), int(p), float(loud)) for start, end, p, loud, _ in heard]


def lead_of(heard, steps):
    """The singing -> the lead, moved by whole octaves to where tunes sit in the training music."""
    voice = one_voice([n for n in heard if n[1] > n[0]])
    octave = 12 * round((MELODY_MIDDLE - np.median([p for _, _, p, _ in voice])) / 12) if voice else 0
    return [(start, p + octave, end - start, loud) for start, end, p, loud in voice if start < steps]


def band_of(heard, steps):
    """What the other instruments play, on the grid: (step, pitch, length, loudness)."""
    return [(round(start), p, max(1, round(end - start)), loud) for start, end, p, loud in heard if round(start) < steps]


def chords_of(band, grid, steps):
    """The band -> one chord per bar (pop songs change chord about once a bar), written every 2 beats like the training data."""
    chroma = librosa.feature.chroma_cqt(y=band, sr=SR)  # how strong each of the 12 note names is, over time
    times = librosa.times_like(chroma, sr=SR)
    bars = [chord_of(chroma[:, (times >= grid[s]) & (times < grid[s + BAR])].sum(1)) for s in range(0, steps, BAR)]
    return [chord for chord in bars for _ in range(BAR // CHORD)]


def listen(path):
    random.seed(0)  # Demucs shifts the audio randomly: the same song should always be heard the same way
    separator = Separator("htdemucs", device="cuda" if torch.cuda.is_available() else "cpu")
    audio, sr = librosa.load(path, sr=separator.samplerate, mono=False)
    audio = np.stack([audio, audio]) if audio.ndim == 1 else audio
    _, stems = separator.separate_tensor(torch.tensor(audio), sr)
    vocals, band = stems["vocals"].mean(0).numpy(), (stems["other"] + stems["bass"]).mean(0).numpy()
    mix = librosa.resample(audio.mean(0), orig_sr=sr, target_sr=SR)

    _, beats = librosa.beat.beat_track(y=mix, sr=SR, units="time")
    grid = np.interp(np.arange(0, len(beats) - 1, 0.25), np.arange(len(beats)), beats)  # the time of every 16th note
    steps = (len(grid) - 1) // CHUNK * CHUNK  # whole 2-bar chunks
    return Song(lead_of(transcribe(vocals, sr, grid), steps), band_of(transcribe(band, sr, grid), steps),
                chords_of(librosa.resample(band, orig_sr=sr, target_sr=SR), grid, steps),
                steps, 60 / np.median(np.diff(beats)), grid[0])
