"""STEP 3 · EVALUATION on 50 chunks from test pieces that nobody trained on.

Three "composers" get the same bars before, 4 chords and tune:
    real      what Mozart, Handel, ... actually wrote (the goal)
    baseline  a simple rule: tune on violins and flute, the chord held below
    model     our GPT
Scores:
    tune kept    share of tune notes the orchestra plays (same time, same note name)   higher = better
    chord fit    share of sounding time on the chord's notes                           real music scores ~0.8
    silence      share of the time when nobody plays (pauses)                          closer to "real" = better
    notes/beat, strings, winds, brass    how busy, and who plays                       closer to "real" = better
"""
import json
import pickle
import random

import torch

from .data import CHORD, CHUNK, FAMILIES, WORK, chord_notes, encode, in_chord
from .train import load, val_loss, write


def baseline(ex):
    """The simple rule: no learning at all."""
    notes = [(s, "strings", p, d) for s, _, p, d in ex["tune"]] + [(s, "winds", p + 12, d) for s, _, p, d in ex["tune"]]
    notes += [(i * CHORD, "strings", 48 + name, CHORD) for i, chord in enumerate(ex["chords"]) for name in chord_notes(chord)]
    return sorted(notes)


def scores(notes, ex):
    played = {(s, p % 12) for s, _, p, _ in notes}
    sounding = sum(d for *_, d in notes) or 1
    busy = {step for s, _, _, d in notes for step in range(s, min(s + d, CHUNK))}
    return {"tune kept": sum((s, p % 12) in played for s, _, p, _ in ex["tune"]) / max(len(ex["tune"]), 1),
            "chord fit": sum(d for s, _, p, d in notes if in_chord(p, ex["chords"][s // CHORD])) / sounding,
            "silence": 1 - len(busy) / CHUNK,
            "notes/beat": len(notes) / (CHUNK / 4),
            **{f: sum(n[1] == f for n in notes) / max(len(notes), 1) for f in FAMILIES}}


def main():
    torch.manual_seed(0)
    test = pickle.load(open(WORK / "data.pkl", "rb"))["test"]
    chunks = random.Random(0).sample([ex for ex in test if len(ex["tune"]) >= 4], 50)
    model = load()
    outputs = {"real": [ex["orchestra"] for ex in chunks],
               "baseline": [baseline(ex) for ex in chunks],
               "model": [write(model, encode(ex)[0])[0] for ex in chunks]}
    results = {}
    for name, notes in outputs.items():
        rows = [scores(n, ex) for n, ex in zip(notes, chunks)]
        results[name] = {k: round(sum(r[k] for r in rows) / len(rows), 3) for k in rows[0]}
        print(f"{name:9s}" + "".join(f"  {k} {v:.2f}" for k, v in results[name].items()))
    results["model"]["test loss"] = round(val_loss(model, random.Random(0).sample(test, 256)), 3)
    print(f"model test loss {results['model']['test loss']}")
    json.dump(results, open(WORK / "test.json", "w"), indent=1)
