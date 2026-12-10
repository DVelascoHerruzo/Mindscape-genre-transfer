"""Build the dataset from the MIDI sources of each genre in config.GENRES.

    python -m vae.prepare                              # classical, pop, metal, jazz
    VAE_GENRES=classical,pop python -m vae.prepare     # the two-genre data of v1 and v2

Sources: MusicNet (classical), the Kaggle pop MIDI set, the metal MIDI site from the
course brief, and jazz from the Lakh MIDI Dataset (songs that both the Tagtraum and the
AllMusic genre labels call Jazz). About 1.6 GB of downloads, mostly Lakh.
Removes duplicates, splits by piece, renders everything with FluidSynth and caches
mels under config.PROCESSED_DIR. Deterministic for a given --seed.
"""

import argparse
import csv
import html
import hashlib
import io
import json
import random
import re
import shutil
import statistics
import subprocess
import tarfile
import urllib.parse
import urllib.request
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import numpy as np
from torch.nn.functional import pad

from . import audio, midi, render, split
from .config import CROP_FRAMES, DATA_DIR, GENRES, PROCESSED_DIR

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
    # Lakh MIDI Dataset (Raffel, CC-BY 4.0), its MSD matches and two genre label sets.
    "lakh/lmd_matched.tar.gz": (
        "http://hog.ee.columbia.edu/craffel/lmd/lmd_matched.tar.gz",
        "621ff830aed771f469e5bfa13dc12a33c6ed69090adeda63d0b5c47783af0191",
    ),
    "lakh/match_scores.json": (
        "http://hog.ee.columbia.edu/craffel/lmd/match_scores.json",
        "267bc606dfa21f0ad0601a4a080972cd4ae8088fe4003b9bb2811b5be060a102",
    ),
    "lakh/msd_tagtraum_cd2c.cls.zip": (
        "https://www.tagtraum.com/genres/msd_tagtraum_cd2c.cls.zip",
        "9c7e3437978a9adc823cabe14260fdaa6cb272e1dbaafa68cb3d65c1a93bcb11",
    ),
    "lakh/msd-topMAGD-genreAssignment.cls": (
        "http://www.ifs.tuwien.ac.at/mir/msd/partitions/msd-topMAGD-genreAssignment.cls",
        "8bb5c2c44b8e632790c19d35e9008b3d12d8d40cca67993d494fa9db15482ca2",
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
# Long sources are cut to a centred excerpt so every genre has roughly 200 training minutes.
EXCERPT_SECONDS = {"classical": 60, "metal": 120}
METAL_PAGE = "https://metal-midi.grahamdowney.com/midi.html"
METAL_MIN_FILES = 150  # the page links 156; one is not a MIDI file
NEEDS = {  # downloads each genre needs
    "classical": ("musicnet_midis.tar.gz", "musicnet_metadata.csv"),
    "pop": ("pop.zip",),
    "jazz": ("lakh/lmd_matched.tar.gz", "lakh/match_scores.json", "lakh/msd_tagtraum_cd2c.cls.zip",
             "lakh/msd-topMAGD-genreAssignment.cls"),
    "metal": (),
}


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


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(raw, genres=GENRES):
    raw.mkdir(parents=True, exist_ok=True)
    wanted = {name for g in genres for name in NEEDS[g]} | {"fluid-soundfont.tar.gz"}
    for name, (url, expected) in SOURCES.items():
        if name not in wanted:
            continue
        path = raw / name
        if not path.exists():
            print("downloading", name)
            path.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(url, timeout=120) as response, open(path, "wb") as f:
                shutil.copyfileobj(response, f)
        actual = sha256(path)
        if actual != expected:
            raise RuntimeError(f"{path} differs from the dataset the team agreed on (sha256 {actual})")

    soundfont = raw / render.SOUNDFONT.name
    if not soundfont.exists():
        with tarfile.open(raw / "fluid-soundfont.tar.gz") as archive:
            soundfont.write_bytes(archive.extractfile("fluid-soundfont-3.1/FluidR3_GM.sf2").read())
    if hashlib.sha256(soundfont.read_bytes()).hexdigest() != SOUNDFONT_SHA256:
        raise RuntimeError(f"{soundfont} is not the soundfont the team agreed on")
    if "metal" in genres:
        download_metal(raw / "metal")


def curl(url, path):
    # The metal site refuses Python's default client, so files are fetched with curl.
    subprocess.run(["curl", "-sSL", "--fail", "--max-time", "60", "-o", str(path), url], check=True)


def download_metal(folder):
    """One file per song from the course's metal MIDI page; the site offers no archive."""
    files = folder / "files"
    if len(list(files.rglob("*.mid"))) + len(list(files.rglob("*.MID"))) >= METAL_MIN_FILES:
        return
    print("downloading metal MIDI files")
    folder.mkdir(parents=True, exist_ok=True)
    curl(METAL_PAGE, folder / "midi.html")
    links = re.findall(r'href="([^"]+\.mid)"', (folder / "midi.html").read_text(errors="replace"), re.I)
    for link in sorted(set(html.unescape(l) for l in links)):
        path = files / link.split("/", 1)[-1]
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            curl(urllib.parse.urljoin(METAL_PAGE, urllib.parse.quote(link)), path)
        except subprocess.CalledProcessError:
            print("  skipped", link)
            continue
        if path.read_bytes()[:4] != b"MThd":
            print("  not a MIDI file:", link)
            path.unlink()


def read_labels(path):
    return read_labels_text(path.read_text())


def jazz_tracks(lakh):
    """Lakh files whose song both label sets call Jazz; each song's best-matching MIDI."""
    with zipfile.ZipFile(lakh / "msd_tagtraum_cd2c.cls.zip") as archive:
        tagtraum = read_labels_text(archive.read("msd_tagtraum_cd2c.cls").decode())
    allmusic = read_labels(lakh / "msd-topMAGD-genreAssignment.cls")
    scores = json.loads((lakh / "match_scores.json").read_text())
    return sorted(
        (track, max(matches, key=matches.get))
        for track, matches in scores.items()
        if tagtraum.get(track) == "Jazz" and allmusic.get(track) == "Jazz"
    )


def read_labels_text(text):
    labels = {}
    for line in text.splitlines():
        if line and not line.startswith("#"):
            track, genre = line.split("\t")[:2]
            labels[track] = genre
    return labels


def load_jazz(lakh):
    """Reads the chosen files out of the 1.4 GB archive once, then from a cache folder."""
    tracks = jazz_tracks(lakh)
    cache = lakh / "jazz"
    paths = {t: cache / f"{t}_{m}.mid" for t, m in tracks}
    missing = {f"{t}/{m}.mid": paths[t] for t, m in tracks if not paths[t].exists()}
    if missing:
        cache.mkdir(exist_ok=True)
        with tarfile.open(lakh / "lmd_matched.tar.gz", "r|gz") as archive:
            for member in archive:
                key = "/".join(member.name.split("/")[-2:])
                if member.isfile() and key in missing:
                    missing[key].write_bytes(archive.extractfile(member).read())
    return [(track, track, midi.parse_midi(paths[track].read_bytes())) for track, _ in tracks]


def load_metal(folder):
    found = []
    for path in sorted(p for p in (folder / "files").rglob("*") if p.suffix.lower() == ".mid"):
        # "Band - Title.mid": songs with the same title (covers) share a group, so one split.
        title = re.sub(r"\W+", " ", path.stem.split("-", 1)[-1]).strip().lower()
        short = re.sub(r"\W+", "_", f"{path.parent.name}_{path.stem}").strip("_")
        found.append((short, title, midi.parse_midi(path.read_bytes())))
    return found


def load_sources(raw, genres=GENRES):
    """Return {genre: [(id, composition key, score)]}; archives are read in memory."""
    found = {}
    if "metal" in genres:
        found["metal"] = load_metal(raw / "metal")
    if "jazz" in genres:
        found["jazz"] = load_jazz(raw / "lakh")
    if "classical" in genres:
        found["classical"] = load_classical(raw)
    if "pop" in genres:
        found["pop"] = []
        with zipfile.ZipFile(raw / "pop.zip") as archive:
            for name in sorted(archive.namelist()):
                if name.endswith(".mid"):
                    short = re.sub(r"\W+", "_", name[:-4]).strip("_")
                    found["pop"].append((short, name, midi.parse_midi(archive.read(name))))
    return found


def load_classical(raw):
    table = io.StringIO((raw / "musicnet_metadata.csv").read_text(encoding="utf-8"))
    composition = {r["id"]: f'{r["composer"]}|{r["composition"]}' for r in csv.DictReader(table)}
    found = []
    with tarfile.open(raw / "musicnet_midis.tar.gz") as archive:
        for member in sorted(archive.getmembers(), key=lambda m: m.name):
            if member.isfile() and member.name.endswith(".mid"):
                name = member.name.rsplit("/", 1)[-1]
                number = re.match(r"\d+", name).group()
                score = midi.parse_midi(archive.extractfile(member).read())
                found.append((number, composition.get(number, number), score))
    return found


def plan_pieces(found, seed):
    pieces = []
    for genre in GENRES:
        kept = [found[genre][i] for i in unique_indices([s for _, _, s in found[genre]])]
        groups = split.group_pieces([k for _, k, _ in kept], [midi.shingles(s) for _, _, s in kept])
        names = split.assign_splits(groups, seed)
        for index, ((pid, _, score), name, group) in enumerate(zip(kept, names, groups)):
            if genre in EXCERPT_SECONDS:
                seconds = EXCERPT_SECONDS[genre]
                start = max(0.0, (midi.duration(score) - seconds) / 2)
                score = midi.excerpt(score, start, seconds)
            if score.notes:
                pieces.append(
                    dict(id=f"{genre}_{pid}", genre=genre, split=name, group=group, index=index, score=score)
                )
    return pieces


def build(seed=0, workers=6):
    raw, out = DATA_DIR / "raw", PROCESSED_DIR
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
