"""Score a checkpoint against the no-learning baselines and export listening examples.

    python -m vae.evaluate --name v1                  # validation: use while tuning
    python -m vae.evaluate --name v1 --split test     # once, for the report

probe     probability of the target genre, from an independent classifier (higher is better)
chroma    are the notes still the same as the input's (higher is better)
ref_error mel distance to the nearest of several valid re-instrumentations of the same
          notes (lower is better). On the "reference" row it is the distance from one
          valid answer to the nearest other one.

Metrics use Griffin-Lim audio so they stay comparable across runs. If BigVGAN is downloaded,
the listening examples are also written with it, to audio_bigvgan/.
"""

import argparse
import json
import math
from collections import defaultdict

import numpy as np
import torch

from . import audio, baselines, probe, vocoder
from .config import DATA_DIR, RUNS_DIR, SAMPLE_RATE, HOP
from .dataset import MelDataset
from .transfer import Bundle, pick_device

STRENGTHS = (0.0, 0.33, 0.66, 1.0)
EXAMPLE_STRENGTHS = (0.66, 1.0)
CLIP_FRAMES = 10 * SAMPLE_RATE // HOP


def nearest_error(output, references):
    errors = []
    for reference in references:
        n = min(output.shape[1], reference.shape[1])
        errors.append(float((output[:, :n] - reference[:, :n]).abs().mean()))
    return min(errors)


def paired_difference(rows, direction, method, baseline, key):
    """Mean per-piece difference with a 95% bootstrap interval."""
    values = {(r["id"], r["method"]): r[key] for r in rows if r["direction"] == direction}
    ids = sorted({i for i, m in values if m == method})
    gaps = np.array([values[i, method] - values[i, baseline] for i in ids])
    gaps = gaps[~np.isnan(gaps)]
    draws = np.random.default_rng(0).choice(gaps, (4000, len(gaps))).mean(1)
    return float(gaps.mean()), float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))


def summarise(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["direction"], row["method"]].append(row)
    out = []
    for (direction, method), members in groups.items():
        summary = {"direction": direction, "method": method, "n": len(members)}
        for key in members[0]:
            if key in ("direction", "method", "id"):
                continue
            values = [m[key] for m in members if not math.isnan(m[key])]
            summary[key] = sum(values) / len(values) if values else math.nan
        out.append(summary)
    return out


def evaluate(name, split, checkpoint, examples=2):
    device = pick_device()
    root, out_dir = DATA_DIR / "processed", RUNS_DIR / name / f"eval_{split}"
    out_dir.mkdir(parents=True, exist_ok=True)

    bundle = Bundle.load(RUNS_DIR / name / checkpoint, device)
    judge = probe.Probe(len(bundle.genres)).to(device).eval()
    judge.load_state_dict(torch.load(RUNS_DIR / "probe.pt", map_location=device, weights_only=True))
    stats = [(m.to(device), s.to(device)) for m, s in MelDataset(root, "train").genre_stats()]
    data = MelDataset(root, split)

    rows, exported, previous = [], defaultdict(int), None
    for number, (item, mel) in enumerate(zip(data.items, data.mels)):
        source = torch.from_numpy(mel[:, :CLIP_FRAMES]).to(device)
        source_wav = audio.mel_to_audio(source, 32)
        unrelated = audio.chroma_similarity(source_wav, previous) if previous is not None else math.nan
        previous = source_wav

        for target, ref_paths in item["references"].items():
            index = bundle.genres.index(target)
            references = [
                torch.from_numpy(np.load(root / p).astype("float32")[:, :CLIP_FRAMES]).to(device)
                for p in ref_paths
            ]
            outputs = {"unchanged": source, "eq_match": baselines.eq_match(source, *stats[index], 1.0)}
            for strength in STRENGTHS:
                outputs[f"vae_{strength:.2f}"] = bundle.transfer(source, target, strength)
            if bundle.examples is not None:
                # One real piece's style instead of the average; pieces rotate so all get used.
                for strength in EXAMPLE_STRENGTHS:
                    outputs[f"example_{strength:.2f}"] = bundle.transfer(source, target, strength, number)

            direction, wavs = f'{item["genre"]}->{target}', {}

            def score(result, name, others):
                wavs[name] = wav = audio.mel_to_audio(result, 32)
                return dict(
                    probe=float(probe.genre_probs(judge, result)[index]),
                    chroma=audio.chroma_similarity(source_wav, wav),
                    ref_error=nearest_error(result, others) if others else math.nan,
                )

            scores = {m: score(result, m, references) for m, result in outputs.items()}
            valid = [
                score(ref, f"reference_{k + 1}", references[:k] + references[k + 1 :])
                for k, ref in enumerate(references)
            ]
            scores["reference"] = {key: float(np.mean([v[key] for v in valid])) for key in valid[0]}
            for method, values in scores.items():
                rows.append(
                    dict(id=item["id"], direction=direction, method=method, chroma_unrelated=unrelated, **values)
                )

            if exported[direction] < examples:
                name = f'{item["genre"]}_to_{target}_{exported[direction]}'
                folder = out_dir / "audio" / name
                folder.mkdir(parents=True, exist_ok=True)
                for method, wav in wavs.items():
                    audio.write_wav(folder / f"{method}.wav", wav)
                if vocoder.available():  # listening copies only; the metrics stay on Griffin-Lim
                    folder = out_dir / "audio_bigvgan" / name
                    folder.mkdir(parents=True, exist_ok=True)
                    mels = dict(outputs, **{f"reference_{k + 1}": r for k, r in enumerate(references)})
                    for method, mel in mels.items():
                        audio.write_wav(folder / f"{method}.wav", vocoder.mel_to_audio(mel, "bigvgan", device))
                exported[direction] += 1

    table = summarise(rows)
    (out_dir / "metrics.json").write_text(json.dumps({"summary": table, "rows": rows}, indent=1))
    print(f"{'direction':20}{'method':14}{'probe':>7}{'chroma':>8}{'ref_error':>11}{'n':>5}")
    for r in table:
        print(f"{r['direction']:20}{r['method']:14}{r['probe']:7.2f}{r['chroma']:8.2f}{r['ref_error']:11.2f}{r['n']:5}")
    floor = [r["chroma_unrelated"] for r in rows if not math.isnan(r["chroma_unrelated"])]
    if floor:
        print(f"chroma between unrelated pieces (the floor): {sum(floor) / len(floor):.2f}")
    comparisons = [("vae_1.00", "eq_match")]
    if bundle.examples is not None:
        comparisons.append(("example_1.00", "vae_1.00"))
    for method, baseline in comparisons:
        print(f"{method} minus {baseline} [95% interval]:")
        for direction in sorted({r["direction"] for r in rows}):
            for key in ("probe", "chroma", "ref_error"):
                gap = paired_difference(rows, direction, method, baseline, key)
                print(f"  {direction:20}{key:10}{gap[0]:+.3f} [{gap[1]:+.3f}, {gap[2]:+.3f}]")
    print("saved", out_dir)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--name", default="v1")
    parser.add_argument("--split", choices=("val", "test"), default="val")
    parser.add_argument("--checkpoint", default="best.pt")
    args = parser.parse_args()
    evaluate(args.name, args.split, args.checkpoint)


if __name__ == "__main__":
    main()
