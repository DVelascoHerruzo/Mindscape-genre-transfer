"""Second look at a scored run: rebuild ceilings and the blur-robust judge (runs/g4_plan.txt).

    python -m vae.judges --names g4_s0 g4_s1 g4L_s0 g4L_s1    # score, then print the report
    python -m vae.judges --names g4_s0 g4_s1 --report-only
    python -m vae.judges --names g4_s0 g4_s1 --split test    # once, for the report

For every clip of the split and target genre this scores, with both judges:
  unchanged, eq_match, vae_0.00, vae_1.00, example_1.00   the same outputs as vae.evaluate
  reference      the five re-instrumentations of the clip (mean)
  ceiling        those references passed through the run's VAE at strength 0: what a perfect transfer
                 would score once the decoder has blurred it
and, per clip, the real clip and its own rebuild against the clip's own genre.
Chroma is taken from the run's metrics.json, since only the judge changes.
"""

import argparse
import json
from collections import defaultdict

import numpy as np
import torch

from . import baselines, probe
from .config import PROBE_PATH, PROCESSED_DIR, ROBUST_PROBE_PATH, RUNS_DIR
from .dataset import MelDataset
from .evaluate import CLIP_FRAMES
from .transfer import Bundle, pick_device

JUDGES = {"first": PROBE_PATH, "robust": ROBUST_PROBE_PATH}
SHOWN = ("unchanged", "eq_match", "example_1.00", "reference", "ceiling")


def harmonic(a, b):
    return 2 * a * b / (a + b) if a + b > 0 else 0.0


@torch.no_grad()
def check_judges(device, count=256):
    """Model-free checks: noise should be "not music"."""
    data = MelDataset(PROCESSED_DIR, "train")
    torch.manual_seed(999)
    noise = probe.not_music(count, data.genre_stats())
    out = {}
    for judge_name, path in JUDGES.items():
        judge = probe.load(path, len(data.genres), device)
        out[judge_name] = float(np.mean([float(probe.genre_probs(judge, n.to(device))[-1]) for n in noise]))
    return out


@torch.no_grad()
def score_run(name, device, split="val"):
    bundle = Bundle.load(RUNS_DIR / name / "best.pt", device)
    judges = {k: probe.load(p, len(bundle.genres), device) for k, p in JUDGES.items()}
    stats = [(m.to(device), s.to(device)) for m, s in MelDataset(PROCESSED_DIR, "train").genre_stats()]
    data = MelDataset(PROCESSED_DIR, split)

    def p(mel, index):
        return {k: float(probe.genre_probs(j, mel)[index]) for k, j in judges.items()}

    def mean_p(mels, index):
        scores = [p(m, index) for m in mels]
        return {k: float(np.mean([s[k] for s in scores])) for k in judges}

    rows, rebuilds = [], []
    for number, (item, mel) in enumerate(zip(data.items, data.mels)):
        source = torch.from_numpy(mel[:, :CLIP_FRAMES]).to(device)
        own = bundle.genres.index(item["genre"])
        rebuilds.append(dict(id=item["id"], genre=item["genre"],
                             real=p(source, own), rebuilt=p(bundle.transfer(source, item["genre"], 0.0), own)))
        for target, ref_paths in item["references"].items():
            index = bundle.genres.index(target)
            references = [
                torch.from_numpy(np.load(PROCESSED_DIR / r).astype("float32")[:, :CLIP_FRAMES]).to(device)
                for r in ref_paths
            ]
            outputs = {
                "unchanged": source,
                "eq_match": baselines.eq_match(source, *stats[index], 1.0),
                "vae_0.00": bundle.transfer(source, target, 0.0),
                "vae_1.00": bundle.transfer(source, target, 1.0),
                "example_1.00": bundle.transfer(source, target, 1.0, number),
            }
            direction = f'{item["genre"]}->{target}'
            for method, result in outputs.items():
                rows.append(dict(id=item["id"], direction=direction, method=method, **p(result, index)))
            rows.append(dict(id=item["id"], direction=direction, method="reference", **mean_p(references, index)))
            rebuilt = [bundle.transfer(r, target, 0.0) for r in references]
            rows.append(dict(id=item["id"], direction=direction, method="ceiling", **mean_p(rebuilt, index)))

    path = RUNS_DIR / name / f"eval_{split}" / "judges.json"
    path.write_text(json.dumps({"rows": rows, "rebuilds": rebuilds}, indent=1))
    return path


def load_run(name, split="val"):
    folder = RUNS_DIR / name / f"eval_{split}"
    scored = json.loads((folder / "judges.json").read_text())
    metrics = json.loads((folder / "metrics.json").read_text())["rows"]
    chroma = {(r["id"], r["direction"], r["method"]): r for r in metrics}
    for row in scored["rows"]:
        old = chroma.get((row["id"], row["direction"], row["method"]))
        row["chroma"] = old["chroma"] if old else float("nan")
        row["logged_probe"] = old["probe"] if old else float("nan")
    return scored


def report(names, split="val"):
    runs = {n: load_run(n, split) for n in names}
    groups = sorted({n.rsplit("_s", 1)[0] for n in names})

    # 1. The first judge, re-run here, must reproduce what vae.evaluate logged.
    gaps = [abs(r["first"] - r["logged_probe"]) for s in runs.values() for r in s["rows"]
            if not np.isnan(r["logged_probe"])]
    print(f"first judge vs logged metrics.json: largest difference {max(gaps):.2e} over {len(gaps)} scores\n")

    def table(rows, judge):
        cells = defaultdict(list)
        for r in rows:
            cells[r["direction"], r["method"]].append(r[judge])
        return {k: float(np.mean(v)) for k, v in cells.items()}

    def headline(rows, judge, method="example_1.00"):
        cells = defaultdict(lambda: ([], []))
        for r in rows:
            if r["method"] == method:
                cells[r["direction"]][0].append(r[judge])
                cells[r["direction"]][1].append(r["chroma"])
        return float(np.mean([harmonic(np.mean(p), np.nanmean(c)) for p, c in cells.values()]))

    for group in groups:
        members = [n for n in names if n.rsplit("_s", 1)[0] == group]
        rows = [r for n in members for r in runs[n]["rows"]]
        rebuilds = [r for n in members for r in runs[n]["rebuilds"]]
        print(f"=== {group} ({', '.join(members)}): mean over seeds")
        for judge in JUDGES:
            t = table(rows, judge)
            directions = sorted({d for d, _ in t})
            print(f"\n[{judge} judge] P(target)")
            print(f"{'direction':22}" + "".join(f"{m:>14}" for m in SHOWN) + f"{'out/ceiling':>13}")
            for d in directions:
                ratio = t[d, "example_1.00"] / max(t[d, "ceiling"], 1e-6)
                print(f"{d:22}" + "".join(f"{t[d, m]:14.2f}" for m in SHOWN) + f"{ratio:13.2f}")
            print(f"{'mean':22}" + "".join(f"{np.mean([t[d, m] for d in directions]):14.2f}" for m in SHOWN))
            print("headline harmonic(probe, chroma), per seed: "
                  + ", ".join(f"{n} {headline(runs[n]['rows'], judge):.3f}" for n in members)
                  + f"; unchanged {headline(rows, judge, 'unchanged'):.3f}, eq {headline(rows, judge, 'eq_match'):.3f}")
            print("real clip -> own rebuild, P(own genre): " + ", ".join(
                f"{g} {np.mean([r['real'][judge] for r in rebuilds if r['genre'] == g]):.2f}"
                f"->{np.mean([r['rebuilt'][judge] for r in rebuilds if r['genre'] == g]):.2f}"
                for g in ("classical", "pop", "metal", "jazz")))
        print()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--names", nargs="+", required=True)
    parser.add_argument("--report-only", action="store_true")
    parser.add_argument("--split", choices=("val", "test"), default="val")
    args = parser.parse_args()
    if not args.report_only:
        device = pick_device()
        print("noise -> P(not music):", {k: round(v, 3) for k, v in check_judges(device).items()})
        for name in args.names:
            print("scored", score_run(name, device, args.split))
    report(args.names, args.split)


if __name__ == "__main__":
    main()
