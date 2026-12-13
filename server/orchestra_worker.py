"""Runs the Orchestra GPT pipeline (orchestra/) on one clip, for server/backends/orchestra.py.

    cd <ORCHESTRA_HOME>            # its work/ holds model.pt; the soundfont is downloaded there on first use
    <orchestra python> orchestra_worker.py input.wav output.wav

It runs in the orchestra environment (Demucs, Basic Pitch, FluidSynth), not in the server's, so the two sets of
dependencies never have to agree. The steps are those of scripts/build_orchestra_demo.py: listen -> arrange ->
to_midi -> FluidSynth, with the start padded by the clip's first beat so the A/B lines up. It prints
"STAGE <fraction> <label>" lines for the server's progress bar and one "DETAIL ..." line at the end.
"""

import logging
import sys
import warnings


def stage(fraction, label):
    print(f"STAGE {fraction} {label}", flush=True)


def main(src, dst):
    logging.disable(logging.WARNING)  # hide harmless library version warnings, as `orchestra` does
    warnings.filterwarnings("ignore")
    stage(0.05, "Loading the GPT")
    import librosa
    import numpy as np
    import soundfile

    from orchestra.compose import arrange, harp
    from orchestra.listen import listen
    from orchestra.play import synth, to_midi
    from orchestra.train import load

    model = load()
    stage(0.15, "Hearing the melody (Demucs + Basic Pitch)")
    song = listen(src)
    if not len(song.lead):
        raise SystemExit("No melody was heard in this clip: the Orchestra GPT needs a clear singer or lead instrument.")
    stage(0.6, "Writing the orchestra")
    notes = arrange(model, song)
    stage(0.85, "Playing it (FluidSynth)")
    audio, rate = synth(to_midi(notes, song.bpm, song.lead, harp(song)))
    mono = audio.mean(1) if audio.ndim == 2 else audio
    seconds = librosa.get_duration(path=str(src))
    mono = np.concatenate([np.zeros(int(song.first_beat * rate)), mono])[:int(seconds * rate)]
    mono = 0.7 * mono / max(abs(mono).max(), 1e-9)
    soundfile.write(dst, mono, rate)
    print(f"DETAIL {song.bpm:.0f} BPM, {len(song.lead)} melody notes", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:3])
