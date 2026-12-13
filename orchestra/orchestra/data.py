"""STEP 1 · DATA: classical orchestral MIDI -> training examples.

The idea: from every orchestral piece we take its TUNE and CHORDS,
and the model learns to write the ORCHESTRA back from them.

  1. download ~4,800 classical MIDI files (Hugging Face, MIT licence)
  2. keep the orchestral ones: at least 3 string / wind / brass parts
  3. put notes on a grid of 16th notes, in 3 families: strings, winds, brass
  4. tune = the top line; chords = the best major/minor chord every 2 beats
  5. cut into 2-bar examples, split by piece into train / val / test
"""
import pickle
import random
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pretty_midi

WORK = Path("work")  # every file the project makes goes here
BAR = 16             # 16th notes per bar (a "bar" is 4 beats: an mp3 tells us beats, not bars)
CHUNK = 2 * BAR      # one example = 2 bars
CHORD = 8            # one chord every 2 beats
MAX_LEN = 640        # longest example in words (keeps training laptop-sized)
MEMORY = 200         # how many of the last words it wrote the model sees again, so that the music flows on
FAMILIES = {"strings": [*range(40, 46), *range(48, 52)], "brass": [*range(56, 64)], "winds": [*range(64, 80)]}  # MIDI instrument numbers
ROOTS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
CHORDS = ROOTS + [r + "m" for r in ROOTS] + ["N"]  # 0-11 major, 12-23 minor, 24 = nothing playing
TEMPLATES = np.array([np.roll([1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0], r) for r in range(12)]     # major: root, 3rd, 5th
                     + [np.roll([1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0], r) for r in range(12)])  # minor: root, flat 3rd, 5th

# A note is (step, family, pitch, length in steps). Tune notes use the family "tune".


def read(path):
    """MIDI file -> notes, or None if the piece is not orchestral."""
    try:
        midi = pretty_midi.PrettyMIDI(str(path))
    except Exception:
        return None  # a few files are broken
    parts = [(f, i) for i in midi.instruments for f in FAMILIES if i.program in FAMILIES[f] and not i.is_drum]
    if len(parts) < 3:
        return None
    beats = midi.get_beats()
    step = lambda seconds: int(round(np.interp(seconds, beats, np.arange(len(beats))) * 4))
    notes = {(step(n.start), f, n.pitch): min(BAR, max(1, step(n.end) - step(n.start))) for f, i in parts for n in i.notes}
    return sorted((s, f, p, d) for (s, f, p), d in notes.items())  # two violins on the same note count once


def tune_of(notes):
    """The tune: at each moment the highest note, unless a higher tune note is still sounding."""
    tune = []
    for s, _, p, d in sorted(notes, key=lambda n: (n[0], -n[2])):
        if tune:
            ts, _, tp, td = tune[-1]
            if ts == s or (s < ts + td and p < tp):
                continue  # same moment, or below a tune note that is still sounding
            if s < ts + td:
                tune[-1] = (ts, "tune", tp, s - ts)  # a higher note takes over: cut the old one short
        tune.append((s, "tune", p, d))
    return tune


def chord_of(weights):
    """How much each of the 12 note names sounds -> best chord (index into CHORDS). Also used on mp3 audio."""
    return 24 if weights.sum() == 0 else int(np.argmax(TEMPLATES @ weights))


def chord_notes(chord):
    """A chord -> its three notes (root, 3rd, 5th) in semitones above C, or nothing if no chord is playing."""
    return [] if chord == 24 else [chord % 12 + k for k in (0, 3 if chord >= 12 else 4, 7)]


def in_chord(pitch, chord):
    return pitch % 12 in [name % 12 for name in chord_notes(chord)]


def examples(notes):
    """A piece -> 2-bar examples {before, tune, chords, orchestra}, each re-timed to start at 0.
    before = what the orchestra played in the 2 bars just before."""
    end = max(s + d for s, _, _, d in notes)
    sounding = np.zeros((end + CHUNK, 12))  # how many notes of each note name sound at each step
    for s, _, p, d in notes:
        sounding[s:s + d, p % 12] += 1
    tune, out = tune_of(notes), []
    for start in range(0, end - CHUNK + 1, CHUNK):
        cut = lambda items, start=start: [(s - start, f, p, d) for s, f, p, d in items if start <= s < start + CHUNK]
        ex = {"before": cut(notes, start - CHUNK), "tune": cut(tune), "orchestra": cut(notes),
              "chords": [chord_of(sounding[start + i:start + i + CHORD].sum(0)) for i in range(0, CHUNK, CHORD)]}
        if ex["orchestra"] and sum(map(len, encode(ex))) <= MAX_LEN:
            out.append(ex)
    return out


# ---------- tokens: the words the model reads and writes ----------

VOCAB = (["PAD", "END", "BEFORE", "TUNE", "ORCHESTRA", "BAR"] + CHORDS + [f"pos{i}" for i in range(BAR)]
         + [f"len{i}" for i in range(1, BAR + 1)] + [f"{f}{p}" for f in ["tune", *FAMILIES] for p in range(128)])
ID = {word: i for i, word in enumerate(VOCAB)}


def words(notes):
    """Notes -> words:  BAR pos0 strings60 len4 winds72 len2 pos4 ...  (pos only when time moves on)."""
    out, last = [], None
    for bar in range(CHUNK // BAR):
        out.append("BAR")
        for s, f, p, d in notes:
            if s // BAR == bar:
                if s != last:
                    out.append(f"pos{s % BAR}")
                    last = s
                out += [f"{f}{p}", f"len{d}"]
    return out


def prompt(chords, tune, before):
    """What the model reads: 4 chords, the tune, and the end of what it wrote before (if anything). It continues after ORCHESTRA."""
    memory = ["BEFORE", *words(before)[-MEMORY:]] if before else []
    return [ID[w] for w in [*(CHORDS[c] for c in chords), "TUNE", *words(tune), *memory, "ORCHESTRA"]]


def encode(ex, shift=0):
    """An example -> (prompt, target) token ids, moved `shift` semitones (more data for free)."""
    if not all(0 <= p + shift < 128 for _, _, p, _ in ex["before"] + ex["tune"] + ex["orchestra"]):
        shift = 0  # would fall off the keyboard
    up = lambda notes: [(s, f, p + shift, d) for s, f, p, d in notes]
    chords = [c if c == 24 else (c + shift) % 12 + 12 * (c >= 12) for c in ex["chords"]]
    return prompt(chords, up(ex["tune"]), up(ex["before"])), [ID[w] for w in words(up(ex["orchestra"]))] + [ID["END"]]


def decode(ids):
    """The model's words -> orchestra notes. Anything malformed is skipped, and the same note at the same moment counts once."""
    out, notes, bar, pos = [VOCAB[i] for i in ids] + ["END"], {}, -1, 0
    for w, nxt in zip(out, out[1:]):
        f = w.rstrip("0123456789")
        if w == "BAR":
            bar, pos = bar + 1, 0
        elif f == "pos":
            pos = int(w[3:])
        elif f in FAMILIES and nxt.startswith("len") and bar >= 0:
            notes[bar * BAR + pos, f, int(w[len(f):])] = int(nxt[3:])
    return sorted((s, f, p, d) for (s, f, p), d in notes.items() if s < CHUNK)


def main():
    from huggingface_hub import snapshot_download
    snapshot_download("drengskapur/midi-classical-music", repo_type="dataset", local_dir=WORK / "midi")
    with ProcessPoolExecutor() as pool:
        pieces = [p for p in pool.map(read, sorted((WORK / "midi").rglob("*.mid")), chunksize=20) if p]
    random.Random(0).shuffle(pieces)
    n = len(pieces) // 20  # 5% of pieces to validate, 5% to test, the rest to train
    split = {"test": pieces[:n], "val": pieces[n:2 * n], "train": pieces[2 * n:]}
    data = {name: [ex for piece in group for ex in examples(piece)] for name, group in split.items()}
    pickle.dump(data, open(WORK / "data.pkl", "wb"))
    print(", ".join(f"{name}: {len(split[name])} pieces, {len(exs)} examples" for name, exs in data.items()))
