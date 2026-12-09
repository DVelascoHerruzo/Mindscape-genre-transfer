"""Minimal MIDI reader: just the notes, instruments and timing we render."""

from collections import defaultdict
from dataclasses import dataclass, replace

DRUM_CHANNEL = 9


@dataclass(frozen=True)
class Note:
    start: float  # seconds
    end: float  # seconds
    pitch: int
    program: int
    drum: bool
    step: int  # onset in sixteenth notes; tempo independent


@dataclass(frozen=True)
class Score:
    notes: list


def _raw_events(data):
    """Return ticks per quarter note and every relevant event across all tracks."""
    if data[:4] != b"MThd":
        raise ValueError("not a MIDI file")
    tpq = int.from_bytes(data[12:14], "big")
    if not tpq or tpq & 0x8000:
        raise ValueError("unsupported MIDI timing")

    pos, events = 8 + int.from_bytes(data[4:8], "big"), []
    while pos + 8 <= len(data):
        kind, size = data[pos : pos + 4], int.from_bytes(data[pos + 4 : pos + 8], "big")
        pos += 8
        end = min(pos + size, len(data))
        if kind != b"MTrk":
            pos = end
            continue

        tick, status = 0, None

        def varlen():
            nonlocal pos
            value = 0
            while True:
                byte = data[pos]
                pos += 1
                value = value << 7 | byte & 127
                if byte < 128:
                    return value

        while pos < end:
            tick += varlen()
            byte = data[pos]
            if byte >= 128:
                pos += 1
            elif status is None:
                raise ValueError("data byte without a status")
            else:
                byte = status

            if byte == 0xFF:  # meta event
                meta = data[pos]
                pos += 1
                length = varlen()
                if meta == 0x51:
                    events.append((tick, 0, "tempo", 0, int.from_bytes(data[pos : pos + length], "big"), 0))
                pos += length
                if meta == 0x2F:
                    break
            elif byte in (0xF0, 0xF7):  # sysex
                length = varlen()
                pos += length
            else:
                status = byte
                kind, channel = byte >> 4, byte & 15
                first = data[pos]
                pos += 1
                if kind in (0xC, 0xD):
                    if kind == 0xC:
                        events.append((tick, 1, "program", channel, first, 0))
                    continue
                second = data[pos]
                pos += 1
                if kind == 9 and second:
                    events.append((tick, 3, "on", channel, first, second))
                elif kind in (8, 9):
                    events.append((tick, 2, "off", channel, first, 0))
        pos = end

    # A stable sort, so tempo/program changes and note-offs precede note-ons on the same tick.
    events.sort(key=lambda e: e[:2])
    return tpq, events


def parse_midi(data):
    try:
        tpq, events = _raw_events(data)
    except IndexError as error:
        raise ValueError("truncated MIDI file") from error

    seconds, last_tick, us_per_quarter = 0.0, 0, 500000
    programs, open_notes, notes = defaultdict(int), defaultdict(list), []
    for tick, _, kind, channel, value, _ in events:
        seconds += (tick - last_tick) * us_per_quarter / tpq / 1e6
        last_tick = tick
        if kind == "tempo":
            us_per_quarter = value
        elif kind == "program":
            programs[channel] = value
        elif kind == "on":
            open_notes[channel, value].append((seconds, programs[channel], round(tick / tpq * 4)))
        elif open_notes[channel, value]:
            start, program, step = open_notes[channel, value].pop(0)
            if seconds > start:
                notes.append(Note(start, seconds, value, program, channel == DRUM_CHANNEL, step))
    return Score(sorted(notes, key=lambda n: (n.start, n.pitch)))


def duration(score):
    return max((n.end for n in score.notes), default=0.0)


def transpose(score, semitones):
    def move(note):
        if note.drum:
            return note
        pitch = note.pitch + semitones
        while pitch > 127:
            pitch -= 12
        while pitch < 0:
            pitch += 12
        return replace(note, pitch=pitch)

    return Score([move(n) for n in score.notes])


def excerpt(score, start, seconds):
    stop = start + seconds
    return Score(
        [
            replace(n, start=n.start - start, end=min(n.end, stop) - start)
            for n in score.notes
            if start <= n.start < stop
        ]
    )


def shingles(score, size=16):
    """Transposition-invariant fingerprints, used to find near-duplicate pieces."""
    pitches = [n.pitch for n in sorted(score.notes, key=lambda n: (n.step, n.pitch)) if not n.drum]
    steps = [b - a for a, b in zip(pitches, pitches[1:])]
    if not steps:
        return set()
    return {tuple(steps[i : i + size]) for i in range(max(1, len(steps) - size + 1))}
