# orchestra: a pop song → a classical orchestra

A song goes in (mp3). We hear its **singer**, its **chords** and its **band**. A flute plays the melody, and a small
**GPT trained on classical scores** writes the orchestra around it. It needs a song with **one clear singer**: see [LIMITATIONS.md](LIMITATIONS.md).

**The idea.** There is no dataset of "pop song → orchestra version", but every orchestral score contains its own tune and
chords. We take those out of real scores and train the model to write the orchestra back (self-supervised learning).

## Get the songs and the trained model

Like the rest of this repository, this folder contains no songs, data or model weights. You can read the results in
[music_to_orchestra.ipynb](music_to_orchestra.ipynb) without them. To run the demo, ask the author of this folder for
`orchestra_extras.zip` (cropped songs, their orchestra versions, the trained model, and the notebook with all its audio). Then, in this folder:

```bash
unzip orchestra_extras.zip
```

Without the zip: rebuild the model with the commands below, and use your own mp3.

## Run it

Run every command from this folder. We tested it on a Mac (Apple M3) only.


```bash
conda env create -f environment.yml    # installs everything, including this package
conda activate orchestra
jupyter lab music_to_orchestra.ipynb   # the whole project in one notebook (no training)
```

Use your own song: put a 30–60 second mp3 in `songs/`, then

```bash
orchestra compose            # every song in songs/ -> output/  (or: orchestra compose my.mp3)
orchestra check              # is the singing heard right? song in your left ear, the melody we heard in your right
```

Rebuild the model from nothing (this replaces the trained one):

```bash
orchestra data               # ~5 min:  download the classical music, make training examples
orchestra train              # ~80 min on a laptop: choose the model size, train it
orchestra evaluate           # ~1 min:  compare with the real composers and a simple rule
```

## The code

| File | What it does |
|---|---|
| `orchestra/data.py` | classical MIDI → 2-bar examples (tune + chords → orchestra), and the words the model reads and writes |
| `orchestra/train.py` | chooses between 4 GPT sizes on validation loss, trains the winner to follow a tune, then to flow on from what it wrote before |
| `orchestra/evaluate.py` | unseen music: real composer, simple rule and model |
| `orchestra/listen.py` | a song → its singer, its band and its chords (Demucs, Basic Pitch, librosa) |
| `orchestra/compose.py` | → the orchestra: flute (melody), strings (chords), harp (the band's notes) and what our model writes |
| `orchestra/play.py` | notes → sound (FluidSynth) |
| `orchestra/check.py` | lets you hear whether the melody was detected correctly |
| `tests/` | tests for the important parts: run `pytest` |

Songs are in `songs/`, results in `output/`, and the data and trained model in `work/`.
It is a normal Python package: `pip install .` gives you the `orchestra` command (FluidSynth comes from conda or `brew install fluidsynth`).

## Limitations and disclaimers

See [LIMITATIONS.md](LIMITATIONS.md): which songs work, what our model does and does not do, and copyright.
