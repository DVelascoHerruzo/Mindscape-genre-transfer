"""A song with a clear singer (mp3) -> a classical orchestra.

    orchestra data              1. download classical MIDI, make training examples
    orchestra train             2. pick the model size and train it
    orchestra evaluate          3. test it against the real music and a simple rule
    orchestra compose           4. turn every song in ./songs into an orchestra (or: orchestra compose my.mp3)
    orchestra check             is the singing heard right? the song in your left ear, the melody we heard in your right

The orchestra versions go into ./output; everything else the steps make goes into ./work
"""
import importlib
import logging
import sys
import warnings

STEPS = ["data", "train", "evaluate", "compose", "check"]


def main():
    step, *args = sys.argv[1:] or ["help"]
    if step not in STEPS:
        return print(__doc__)
    logging.disable(logging.WARNING)  # hide harmless library version warnings
    warnings.filterwarnings("ignore")
    from .data import WORK
    WORK.mkdir(exist_ok=True)
    importlib.import_module(f"orchestra.{step}").main(*args)


if __name__ == "__main__":
    main()
