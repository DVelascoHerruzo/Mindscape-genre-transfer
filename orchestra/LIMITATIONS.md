# Limitations and disclaimers

## It does not work for any song

| The song needs | Why | Otherwise |
|---|---|---|
| **One clear singer** | the melody comes only from the voice | no singer = no melody; rap has no sung tune; backing vocals and heavy echo give wrong notes |
| **Slow, held notes** | short syllables are hard to turn into notes | notes go missing: about 15–20% of the singing in our two test songs |
| **Simple chords** | we only know major and minor, one chord per bar | wrong chords make *everything* behind the singer sound wrong. We think this is why *Espresso* is weaker than *Someone You Loved* |
| **A steady beat, 4 beats per bar** | all notes are placed on one grid | waltzes and changing tempos drift off the grid |
| **A tune that carries the song** | words, drums and special sounds are lost | songs built on a beat or a sound become hard to recognise |

## What "classical" means here

* It is an *arrangement* for classical instruments, not a new classical composition: no developing themes, no planned build-up or ending.
* The sound comes from a free set of recorded instruments, not real players. It cannot slide between notes or pronounce words.

## Who does what

Only the GPT that writes the orchestra was trained by us.

| Part | Made by |
|---|---|
| separating the singer from the band | Demucs (pretrained) |
| turning sound into notes | Basic Pitch by Spotify (pretrained) |
| beats and chords | librosa and a simple rule |
| melody (flute), held chords (strings), harp | copied from the song by simple rules |
| **the rest of the orchestra** | **our GPT**: it writes 16 versions of every 2 bars, and we keep the one most like the song's band |

## Limits of the model

* It learned from Classical and Baroque scores, so it is better at classical music than at pop.
* It writes 2 bars at a time and remembers only about the last 2 bars it wrote, not the whole piece.
* It is small (3.4 million parameters) and was trained for about 80 minutes on a laptop; it was still improving when we stopped.

## Limits of our evaluation

* The scores measure the model on classical music. In that test it sees the *real* bars before each excerpt, which makes it a little easier.
* A song has no correct orchestra version to compare with, so we chose by ear, mostly with one listener and two songs.
* Scores and ears can disagree: another melody detector (CREPE) scored better (0.75 against 0.61–0.67) but sounded worse.

## Copyright

The songs belong to their artists and labels. They are used here only as short excerpts for a university project.
**Do not publish the `songs/` and `output/` folders, or the notebook with its audio inside.**
