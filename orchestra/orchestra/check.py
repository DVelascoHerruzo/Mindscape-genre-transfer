"""Is the singing heard right? The song plays in your LEFT ear, the melody we heard (on the flute) in your RIGHT ear.
Where the flute goes quiet or plays something else, the melody detection failed."""
import librosa
import numpy as np
import soundfile

from .compose import OUTPUT, song_files
from .listen import listen
from .play import synth, to_midi


def main(*paths):
    for path in song_files(paths):
        heard = listen(path)
        melody, sr = synth(to_midi([], heard.bpm, heard.lead))
        song, _ = librosa.load(path, sr=sr)
        melody = np.concatenate([np.zeros(int(heard.first_beat * sr)), melody.mean(1), np.zeros(len(song))])[:len(song)]
        ears = np.stack([song / abs(song).max(), melody / max(abs(melody).max(), 1e-9)], axis=1)
        out = OUTPUT / f"{path.stem}_melody_check.mp3"
        soundfile.write(out, 0.9 * ears, sr, format="MP3")
        print(f"{path.stem}: {len(heard.lead)} melody notes -> {out}")
