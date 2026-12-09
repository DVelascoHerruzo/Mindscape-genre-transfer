"""Build the team's shared dataset from the two assigned MIDI sets.

    python -m vae.prepare

Downloads about 135 MB (mostly the soundfont), removes duplicates, splits by piece,
renders everything with FluidSynth and caches mels under data/processed/.
Deterministic for a given --seed.
"""

import argparse
import csv
import hashlib
import io
import json
import random
import re
import statistics
import tarfile
import urllib.request
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import numpy as np
from torch.nn.functional import pad

from . import audio, midi, render, split
from .config import CROP_FRAMES, DATA_DIR, GENRES

SOURCES = {
    "pop.zip": (
        "https://www.kaggle.com/api/v1/datasets/download/kritanjalijain/music-midi-dataset",
        "57ea71b0ef403b2ef64058033fe7df4d2d782258de0021215d24f5a6a8098c06",
    ),
    "musicnet_midis.tar.gz": (
        "https://zenodo.org/records/5120004/files/musicnet_midis.tar.gz?download=1",
        "943cc47731ec5f397bd6fbab4dff78342472890cd484bd30ffb2e16047eef908",
    ),
    "musicnet_metadata.csv": (
        "https://zenodo.org/records/5120004/files/musicnet_metadata.csv?download=1",
        "1308d938bafb594e3b0471f2bdda3630da352f881857f265f92114cf398de7ca",
    ),
    "fluid-soundfont.tar.gz": (  # FluidR3 by Frank Wen, MIT licence, via Debian
        "https://deb.debian.org/debian/pool/main/f/fluid-soundfont/fluid-soundfont_3.1.orig.tar.gz",
        "2621acaa1c78e4abdb24bdd163230cc577e61276936d6aa6e3180582142f0343",
    ),
}
SOUNDFONT_SHA256 = "74594e8f4250680adf590507a306655a299935343583256f3b722c48a1bc1cb0"
DONORS = 5  # references per held-out piece, for scoring
PAIR_DONORS = 2  # restyled versions per training file, for paired training
SHIFTS = (0, -4, -2, 2, 4)  # semitones
CLASSICAL_SECONDS = 60  # per piece; there is 30x more classical than pop


def shifts_for(genre, split_name, index):
    if split_name != "train":
        return [0]
    # Pop is scarce, so it gets every key. Classical gets one, from the same set.
    return list(SHIFTS) if genre == "pop" else [SHIFTS[index % len(SHIFTS)]]


def donor_count(split_name):
    return PAIR_DONORS if split_name == "train" else DONORS


def donor_key(seed, piece_id, shift, split_name, genre):
    """Each training key shift gets its own donors; held-out keys stay as first published."""
    if split_name == "train":
        return f"{seed}:{piece_id}:{shift:+d}:{genre}"
    return f"{seed}:{piece_id}:{genre}"


def unique_indices(scores):
    seen, keep = set(), []
    for i, score in enumerate(scores):
        key = frozenset((n.step, n.pitch, n.drum) for n in score.notes)
        if key not in seen:
            seen.add(key)
            keep.append(i)
    return keep


def mostly_has_drums(scores):
    return sum(any(n.drum for n in s.notes) for s in scores) > len(scores) / 2


def pick_donors(pool, key, count=DONORS):
    """Real pieces of the target genre with different line-ups (piano, quartet, winds...).

    There is no single correct pop or classical instrumentation, so we keep several.
    """
    order = list(range(len(pool)))
    random.Random(key).shuffle(order)
    seen, donors = set(), []
    for i in order:
        lineup = frozenset(n.program for n in pool[i].notes if not n.drum)
        if lineup and lineup not in seen:
            seen.add(lineup)
            donors.append(pool[i])
    return donors[:count]


def restyle(score, donor, keep_drums):
    """Same notes, each played by whichever donor instrument sits nearest that pitch."""
    pitches = defaultdict(list)
    for note in donor.notes:
        if not note.drum:
            pitches[note.program].append(note.pitch)
    centres = [(statistics.median(p), program) for program, p in sorted(pitches.items())]

    notes = []
    for note in score.notes:
        if not note.drum:
            _, program = min(centres, key=lambda c: abs(c[0] - note.pitch))
            notes.append(replace(note, program=program))
        elif keep_drums:
            notes.append(note)
    return midi.Score(notes)


def download(raw):
    raw.mkdir(parents=True, exist_ok=True)
    for name, (url, expected) in SOURCES.items():
        path = raw / name
        if not path.exists():
            print("downloading", name)
            with urllib.request.urlopen(url, timeout=120) as response:
                path.write_bytes(response.read())
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise RuntimeError(f"{path} differs from the dataset the team agreed on (sha256 {actual})")

    soundfont = raw / render.SOUNDFONT.name
    if not soundfont.exists():
        with tarfile.open(raw / "fluid-soundfont.tar.gz") as archive:
            soundfont.write_bytes(archive.extractfile("fluid-soundfont-3.1/FluidR3_GM.sf2").read())
    if hashlib.sha256(soundfont.read_bytes()).hexdigest() != SOUNDFONT_SHA256:
        raise RuntimeError(f"{soundfont} is not the soundfont the team agreed on")


def load_sources(raw):
    """Return {genre: [(id, composition key, score)]}; archives are read in memory."""
    table = io.StringIO((raw / "musicnet_metadata.csv").read_text(encoding="utf-8"))
    composition = {r["id"]: f'{r["composer"]}|{r["composition"]}' for r in csv.DictReader(table)}

    found = {"classical": [], "pop": []}
    with tarfile.open(raw / "musicnet_midis.tar.gz") as archive:
        for member in sorted(archive.getmembers(), key=lambda m: m.name):
            if member.isfile() and member.name.endswith(".mid"):
                name = member.name.rsplit("/", 1)[-1]
                number = re.match(r"\d+", name).group()
                score = midi.parse_midi(archive.extractfile(member).read())
                found["classical"].append((number, composition.get(number, number), score))
    with zipfile.ZipFile(raw / "pop.zip") as archive:
        for name in sorted(archive.namelist()):
            if name.endswith(".mid"):
                short = re.sub(r"\W+", "_", name[:-4]).strip("_")
                found["pop"].append((short, name, midi.parse_midi(archive.read(name))))
    return found


def plan_pieces(found, seed):
    pieces = []
    for genre in GENRES:
        kept = [found[genre][i] for i in unique_indices([s for _, _, s in found[genre]])]
        groups = split.group_pieces([k for _, k, _ in kept], [midi.shingles(s) for _, _, s in kept])
        names = split.assign_splits(groups, seed)
        for index, ((pid, _, score), name, group) in enumerate(zip(kept, names, groups)):
            if genre == "classical":
                start = max(0.0, (midi.duration(score) - CLASSICAL_SECONDS) / 2)
                score = midi.excerpt(score, start, CLASSICAL_SECONDS)
            if score.notes:
                pieces.append(
                    dict(id=f"{genre}_{pid}", genre=genre, split=name, group=group, index=index, score=score)
                )
    return pieces


def build(seed=0, workers=6):
    raw, out = DATA_DIR / "raw", DATA_DIR / "processed"
    render.check_version()
    download(raw)
    for folder in ("mels", "references"):
        (out / folder).mkdir(parents=True, exist_ok=True)
        for stale in (out / folder).glob("*.npy"):
            stale.unlink()

    pieces = plan_pieces(load_sources(raw), seed)
    # Donors come from train only, so references reveal nothing about held-out pieces.
    pools = {g: [p["score"] for p in pieces if p["genre"] == g and p["split"] == "train"] for g in GENRES}
    drums = {g: mostly_has_drums(pools[g]) for g in GENRES}

    def make(job):
        piece, shift = job
        base = midi.transpose(piece["score"], shift)
        wav = render.render(base)
        first, last = audio.sound_bounds(wav)
        mel = audio.log_mel(audio.level(wav[first:last]))
        if mel.shape[1] < CROP_FRAMES:
            return None
        name = f'{piece["id"]}_{shift:+d}'
        np.save(out / "mels" / f"{name}.npy", mel.numpy().astype("float16"))
        item = {k: piece[k] for k in ("id", "genre", "split", "group")}
        item.update(mel=f"mels/{name}.npy", frames=mel.shape[1], shift=shift, references={})

        # Held out: valid answers for scoring. Train: targets for paired training.
        # Both are trimmed exactly like their source, so they stay time-aligned.
        for genre in GENRES:
            if genre == piece["genre"]:
                continue
            paths = []
            key = donor_key(seed, piece["id"], shift, piece["split"], genre)
            for k, donor in enumerate(pick_donors(pools[genre], key, donor_count(piece["split"]))):
                styled = restyle(base, donor, keep_drums=drums[genre])
                if not styled.notes:
                    continue
                ref = render.render(styled)
                ref = pad(ref, (0, max(0, last - len(ref))))[first:last]
                if ref.abs().max() < 1e-5:
                    continue
                path = f"references/{name}_to_{genre}_{k}.npy"
                np.save(out / path, audio.log_mel(audio.level(ref)).numpy().astype("float16"))
                paths.append(path)
            if paths:
                item["references"][genre] = paths
        return item

    jobs = [(p, s) for p in pieces for s in shifts_for(p["genre"], p["split"], p["index"])]
    with ThreadPoolExecutor(workers) as pool:
        items = []
        for done, item in enumerate(pool.map(make, jobs), 1):
            if item:
                items.append(item)
            if done % 50 == 0 or done == len(jobs):
                print(f"rendered {done}/{len(jobs)}", flush=True)

    manifest = {"seed": seed, "genres": list(GENRES), "synth": render.SYNTH_VERSION,
                "soundfont_sha256": SOUNDFONT_SHA256, "items": items}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    for genre in GENRES:
        for name in ("train", "val", "test"):
            rows = [i for i in items if i["genre"] == genre and i["split"] == name]
            minutes = sum(i["frames"] for i in rows) * 512 / 44100 / 60
            print(f"{genre:10} {name:5} pieces={len({i['id'] for i in rows}):3} files={len(rows):3} min={minutes:.1f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--seed", type=int, default=0)
    build(parser.parse_args().seed)
