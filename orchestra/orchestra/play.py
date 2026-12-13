"""STEP 4b · PLAY: notes -> MIDI -> sound. FluidSynth plays the orchestra in a concert-hall reverb."""
import math
import subprocess
import tempfile
import urllib.request

import pretty_midi
import soundfile

from .data import WORK

LOUD = {"chords": 75}  # the held chords; the model's notes are softer (40) and the lead is louder (85-115)
FLUTE = 73             # plays the lead: clear and soft (an oboe has 82% of its sound at 1-2 kHz, where it hurts the ear; a flute 8%)
HARP = 46              # plays what the song's band plays: it is the orchestra's closest instrument to a piano or guitar
SOUNDFONT = WORK / "GeneralUser-GS.sf2"  # the recorded instruments: free, 32 MB, downloaded once
SOUNDFONT_URL = "https://github.com/mrbumpy409/GeneralUser-GS/raw/main/GeneralUser-GS.sf2"
HALL = ["-o", "synth.reverb.room-size=0.8", "-o", "synth.reverb.level=0.8", "-o", "synth.reverb.width=1"]


def instrument(family, pitch):
    """Family + pitch -> a General MIDI instrument number."""
    if family in ("strings", "chords"):
        return 48 if pitch >= 48 else 42 if pitch >= 36 else 43  # string section, cellos, double basses
    if family == "winds":
        return 73 if pitch >= 72 else 71 if pitch >= 55 else 70  # flutes, clarinets, bassoons
    return 56 if pitch >= 67 else 60 if pitch >= 48 else 57      # trumpets, horns, trombones


def no_repeats(notes):
    """An instrument plays a given pitch once at a time.
    (The model once wrote the same trumpet note 218 times at one moment: FluidSynth never stopped playing it.)"""
    playing = {}  # (instrument, pitch) -> its notes so far, as [start, family, pitch, length]
    for s, f, p, d in sorted(notes):
        before = playing.setdefault((instrument(f, p), p), [])
        if before and before[-1][0] == s:
            before[-1][3] = max(before[-1][3], d)  # the same note twice: keep the longer one
        else:
            if before:
                before[-1][3] = min(before[-1][3], s - before[-1][0])  # still sounding: stop it before playing it again
            before.append([s, f, p, d])
    return sorted(tuple(n) for group in playing.values() for n in group)


def sing(lead, step):
    """The lead on the flute, played like the singer: their timing and loudness, joined-up notes, a gentle swell on long ones."""
    flute = pretty_midi.Instrument(program=FLUTE)
    nexts = [s for s, *_ in lead[1:]] + [float("inf")]
    for (s, p, d, loud), nxt in zip(lead, nexts):
        end = nxt if nxt - s - d < 2 else s + d  # sing on into a short gap
        start, end = s * step, end * step
        flute.notes.append(pretty_midi.Note(velocity=int(85 + 30 * min(1, max(0, (loud - 0.3) / 0.4))), pitch=p, start=start, end=end))
        swell = 15 * min(1, end - start)  # short notes stay almost even
        for i in range(20):  # many tiny steps, or we would hear each one as a new note
            level = 105 + swell * math.sin(math.pi * i / 20)
            flute.control_changes.append(pretty_midi.ControlChange(11, int(level), start + i / 20 * (end - start)))  # 11 = expression
    return flute


def pluck(harp, step):
    """The band's own notes, softly on the harp."""
    track = pretty_midi.Instrument(program=HARP)
    track.notes = [pretty_midi.Note(velocity=int(45 + 35 * min(1, loud)), pitch=p, start=s * step, end=(s + d) * step) for s, p, d, loud in harp]
    return track


def to_midi(notes, bpm, lead=(), harp=()):
    midi, step, tracks = pretty_midi.PrettyMIDI(initial_tempo=bpm), 60 / bpm / 4, {}
    for s, f, p, d in notes:
        program = instrument(f, p)
        track = tracks.setdefault(program, pretty_midi.Instrument(program=program))
        track.notes.append(pretty_midi.Note(velocity=LOUD.get(f, 40), pitch=p, start=s * step, end=(s + d) * step))
    midi.instruments = [track for track in [*tracks.values(), sing(lead, step), pluck(harp, step)] if track.notes]
    for track in midi.instruments:
        track.control_changes.append(pretty_midi.ControlChange(91, 100, 0))  # send every instrument into the hall
    return midi


def synth(midi):
    """MIDI -> (audio, sample rate)."""
    if not SOUNDFONT.exists():
        urllib.request.urlretrieve(SOUNDFONT_URL, SOUNDFONT)
    with tempfile.TemporaryDirectory() as tmp:
        midi.write(f"{tmp}/in.mid")
        subprocess.run(["fluidsynth", "-ni", "-g", "0.6", "-r", "44100", *HALL, "-F", f"{tmp}/out.wav", str(SOUNDFONT), f"{tmp}/in.mid"],
                       check=True, capture_output=True, timeout=120)
        return soundfile.read(f"{tmp}/out.wav")


def to_mp3(midi, path):
    audio, sr = synth(midi)
    soundfile.write(path, 0.7 * audio / max(abs(audio).max(), 1e-9), sr, format="MP3")
