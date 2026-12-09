"""Render scores to audio with FluidSynth and one soundfont, on any OS."""

import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np
import torch

from . import midi
from .config import DATA_DIR, SAMPLE_RATE

VELOCITY = 90  # constant on purpose: the pop files have no dynamics, so dynamics would leak genre
TAIL_SECONDS = 1.0
SOUNDFONT = DATA_DIR / "raw" / "FluidR3_GM.sf2"
SYNTH_VERSION = "2.6.2"
SYNTH_ENV = "mindscape-synth"
TICKS_PER_QUARTER = SAMPLE_RATE // 2  # at 120 BPM one tick is exactly one sample

INSTALL_HELP = f"""FluidSynth was not found.
  macOS / Linux: conda create -n {SYNTH_ENV} -c conda-forge fluidsynth={SYNTH_VERSION}
  Windows:       unzip fluidsynth-v{SYNTH_VERSION}-win10-x64-cpp11.zip from
                 https://github.com/FluidSynth/fluidsynth/releases
                 and set FLUIDSYNTH to the full path of fluidsynth.exe"""


def find_fluidsynth():
    """$FLUIDSYNTH, else the dedicated conda env next to this one, else PATH."""
    chosen = os.environ.get("FLUIDSYNTH")
    if chosen:
        if Path(chosen).is_file():
            return chosen
        raise RuntimeError(f"FLUIDSYNTH={chosen} does not exist.\n{INSTALL_HELP}")
    here = Path(sys.prefix)
    for envs in (here / "envs", here.parent):
        candidate = envs / SYNTH_ENV / "bin" / "fluidsynth"
        if candidate.is_file():
            return str(candidate)
    found = shutil.which("fluidsynth")
    if found:
        return found
    raise RuntimeError(INSTALL_HELP)


def check_version():
    output = subprocess.run([find_fluidsynth(), "--version"], capture_output=True, text=True).stdout
    if SYNTH_VERSION not in output:
        raise RuntimeError(f"Everyone must render with FluidSynth {SYNTH_VERSION}.\n{INSTALL_HELP}")


def midi_events(score):
    counts = Counter(n.program for n in score.notes if not n.drum)
    channels = [c for c in range(16) if c != midi.DRUM_CHANNEL]
    used = dict(zip([p for p, _ in counts.most_common(len(channels))], channels))

    events = [(0, 0xC0 | channel, program, 0) for program, channel in used.items()]
    for n in score.notes:
        channel = midi.DRUM_CHANNEL if n.drum else used.get(n.program, 0)
        events.append((round(n.start * SAMPLE_RATE), 0x90 | channel, n.pitch, VELOCITY))
        events.append((round(n.end * SAMPLE_RATE), 0x80 | channel, n.pitch, 0))
    order = {0xC0: 0, 0x80: 1, 0x90: 2}
    return sorted(events, key=lambda e: (e[0], order[e[1] & 0xF0]))


def _varlen(value):
    out = [value & 127]
    while value > 127:
        value >>= 7
        out.append(128 | (value & 127))
    return bytes(reversed(out))


def midi_file(score, total):
    """A clean one-track MIDI file holding only what we intend to play."""
    body, now = b"\x00\xff\x51\x03" + (500000).to_bytes(3, "big"), 0
    for tick, status, first, second in midi_events(score):
        data = [status, first] if status & 0xF0 == 0xC0 else [status, first, second]
        body += _varlen(tick - now) + bytes(data)
        now = tick
    body += _varlen(max(0, total - now)) + b"\xff\x2f\x00"
    header = (6).to_bytes(4, "big") + bytes([0, 0, 0, 1]) + TICKS_PER_QUARTER.to_bytes(2, "big")
    return b"MThd" + header + b"MTrk" + len(body).to_bytes(4, "big") + body


def render(score):
    total = int((midi.duration(score) + TAIL_SECONDS) * SAMPLE_RATE)
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder) / "in.mid", Path(folder) / "out.raw"
        source.write_bytes(midi_file(score, total))
        command = [
            find_fluidsynth(), "-q", "-n", "-i",
            "-r", str(SAMPLE_RATE),
            "-g", "0.3",
            "-o", "synth.cpu-cores=1",
            "-o", "synth.lock-memory=0",
            "-o", "synth.polyphony=512",
            "-o", "synth.midi-bank-select=gm",
            "-o", "synth.chorus.active=0",
            "-T", "raw", "-O", "float",
            "-F", str(target),
            str(SOUNDFONT), str(source),
        ]
        done = subprocess.run(command, capture_output=True, text=True)
        if done.returncode or not target.exists() or not target.stat().st_size:
            raise RuntimeError(f"FluidSynth failed: {done.stderr.strip()}")
        stereo = np.fromfile(target, dtype="<f4").reshape(-1, 2)
    mono = torch.from_numpy(stereo.mean(axis=1))[:total]
    return torch.nn.functional.pad(mono, (0, total - len(mono)))
