"""STEP 4 · COMPOSE: every song in songs/ -> a classical orchestra in output/.

listen.py hears the singer, the chords and the band. The orchestra then has four layers:

    lead     the flute, in front, with the singer's timing and loudness
    chords   the strings hold each chord: a calm, steady bed
    colour   our GPT writes the orchestra around them, 2 bars at a time, in 16 versions:
             we keep the one that is most like what the band plays at that moment
    harp     plays the band's own notes, softly
"""
from pathlib import Path

import numpy as np
import torch

from .data import BAR, CHORD, CHUNK, chord_notes, in_chord, prompt
from .listen import listen
from .play import no_repeats, to_midi, to_mp3
from .train import load, write

OUTPUT = Path("output")
VERSIONS = 16
HIGHEST = {"chords": 84, "strings": 84, "winds": 79, "brass": 76}  # highest comfortable pitch (60 = middle C)


def picture(notes):
    """(step, pitch, length, loudness) notes -> their rhythm (what starts when) and harmony (which note names sound when)."""
    rhythm, harmony = np.zeros(CHUNK), np.zeros((CHUNK, 12))
    for s, p, d, loud in notes:
        rhythm[s] += loud
        harmony[s:s + d, p % 12] += loud
    return rhythm, harmony


def likeness(notes, band):
    """How much the orchestra's notes are like the band's: 0 = not at all, 2 = same rhythm and same harmony."""
    same = lambda a, b: (a * b).sum() / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9)
    return sum(same(a, b) for a, b in zip(picture([(s, p, d, 1) for s, _, p, d in notes]), picture(band)))


def colour(model, song):
    """The model writes the orchestra, 2 bars at a time, seeing what it wrote before."""
    torch.manual_seed(0)  # the same song always gives the same orchestra
    notes, before = [], []
    for start in range(0, song.steps, CHUNK):
        here = lambda items: [(n[0] - start, *n[1:]) for n in items if start <= n[0] < start + CHUNK]
        tune, band, chords = here(song.melody), here(song.band), song.chords[start // CHORD:(start + CHUNK) // CHORD]
        sung = {(s, p % 12) for s, _, p, _ in tune}
        fits = lambda notes: [n for n in notes if in_chord(n[2], chords[n[0] // CHORD]) or (n[0], n[2] % 12) in sung]
        before = max(write(model, prompt(chords, tune, before), VERSIONS), key=lambda version: likeness(fits(version), band))
        notes += [(s + start, f, p, d) for s, f, p, d in fits(before)]
    return notes


def harp(song):
    """The band's clear notes that fit the chord, in the harp's middle register."""
    notes = {}
    for s, p, d, loud in song.band:
        if loud > 0.3 and in_chord(p, song.chords[s // CHORD]):
            notes.setdefault((s, p + 12 if p < 48 else p), (max(2, d), loud))
    return [(s, p, d, loud) for (s, p), (d, loud) in notes.items()]


def held_chords(chords):
    """The strings hold each chord, with its root in the bass. A note that is also in the next chord is simply held on,
    and the others overlap the next chord a little: if the strings let go at every chord, we hear a small pause."""
    notes, holding = [], {}  # holding: pitch -> its note [start, family, pitch, length]
    for i, chord in enumerate(chords):
        names = chord_notes(chord)
        pitches = [60 + name % 12 for name in names] + [36 + name for name in names[:1]]
        for p in pitches:
            if p in holding:
                holding[p][3] += CHORD
            else:
                holding[p] = [i * CHORD, "chords", p, CHORD + 1]
                notes.append(holding[p])
        holding = {p: holding[p] for p in pitches}
    return [tuple(n) for n in notes]


def not_too_high(note):
    """Bring a note down, an octave at a time, until its instrument can play it comfortably."""
    s, f, p, d = note
    while p > HIGHEST[f]: p -= 12
    return s, f, p, d


def arrange(model, song):
    """The chords and the model's colour: everything behind the lead, except the harp."""
    return no_repeats([not_too_high(n) for n in held_chords(song.chords) + colour(model, song)])


def song_files(paths):
    """The songs asked for, or every mp3 in songs/."""
    OUTPUT.mkdir(exist_ok=True)
    return [Path(p) for p in paths] or sorted(Path("songs").glob("*.mp3"))


def main(*paths):
    model = load()
    for path in song_files(paths):
        song = listen(path)
        out = OUTPUT / f"{path.stem}.mp3"
        to_mp3(to_midi(arrange(model, song), song.bpm, song.lead, harp(song)), out)
        print(f"{path.stem}: {song.bpm:.0f} BPM, {song.steps // BAR} bars, {len(song.lead)} melody notes -> {out}", flush=True)
