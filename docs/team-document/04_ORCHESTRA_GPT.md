# Orchestra GPT: from a pop song to a classical orchestra

*Approach 4 · William · code and notebook: [`orchestra/`](../../orchestra/), [`music_to_orchestra.ipynb`](../../orchestra/music_to_orchestra.ipynb)*

## Idea

A song goes in (MP3). We hear its **singer**, its **chords** and its **band**. A flute plays the melody, and a small **GPT that we trained from scratch on classical scores** writes the orchestra around it.

There is no dataset of "pop song → orchestra version". But every orchestral score already contains its own tune and chords. So we take the tune and the chords out of real scores and train the model to write the orchestra back. This is **self-supervised learning**: the labels come from the data itself.

Unlike the three audio models (VAE, ACE-Step + LoRA, MusicGen), this approach works on **notes (symbolic music)**, not on sound, and it does one direction: a song with a melody → classical orchestra.

## Data and preprocessing

- **Source:** 4,796 classical MIDI files ([drengskapur/midi-classical-music](https://huggingface.co/datasets/drengskapur/midi-classical-music), MIT licence). We keep the **986 orchestral pieces**.
- **Tune** = the highest line. **Chords** = the nearest major or minor chord, every 2 beats.
- Each piece is cut into **2-bar examples**. The split is **by piece**, so the test music is always new to the model.

| | Train | Validation | Test |
|---|--:|--:|--:|
| Pieces | 888 | 49 | 49 |
| Two-bar examples | 61,158 | 2,751 | 3,728 |

**Tokens.** The model reads and writes music as words: `pos4` = when, `strings60` = which instrument family and which note, `len4` = how long. It reads the 4 chords, the tune and the end of what it wrote before, then writes the next 2 bars:

```
reads :  A D# D F TUNE BAR pos0 tune85 len6 pos12 tune82 len2 ... BEFORE ... strings57 len4 ORCHESTRA
writes:  BAR pos0 brass69 len6 strings45 len6 strings57 len6 strings61 len6 ... END
```

## Model and model selection

- **Architecture:** GPT-2 (Hugging Face Transformers), decoder-only, trained from scratch. The final model is 4 layers × 256 wide, **3,470,592 parameters**, context of 640 tokens.
- **Choosing the size by successive halving.** Four sizes compete. After each round the worse half is dropped. The score is the **validation loss**, which measures how surprised the model is by music it has never seen (lower is better).

| Size (layers, width) | Step 300 | Step 900 | Step 3000 |
|---|--:|--:|--:|
| tiny (2, 128) | 3.093 | | |
| deep (4, 128) | 3.063 | | |
| wide (2, 256) | 2.793 | 2.153 | |
| **big (4, 256)** | 2.840 | **2.148** | **1.384** |

Learning rate 3e-4, batch 16. Training took about **80 minutes on a laptop** (Apple M3), and the loss was still falling when we stopped.

## Giving the model a memory: tune first, then memory

The first model wrote every 2 bars without knowing what came before, and we heard small pauses. So we continued training for **4,000 steps**, now also showing it the bars it had just written. The validation loss with memory went 1.262 → 1.056 → 0.952 → **0.862** (steps 4000–7000). The same model without memory scored 1.329.

**A mistake we learned from.** We first trained a new model on both tasks at once. It took a shortcut: it copied its memory and ignored the tune. We caught this by giving it a *wrong* tune: its score hardly changed. Teaching the tune first and the memory second fixed it.

| Share of the tune kept | Right tune | Wrong tune |
|---|--:|--:|
| Both at once | 0.28 | 0.21 |
| Tune first, then memory | **0.96** | 0.22 |

## Evaluation on unseen classical music

We used **50 two-bar excerpts from the test pieces**. Three "composers" get the same bars before, the same 4 chords and the same tune:
- the **real** composer (Mozart, Handel, …);
- a **simple rule** with no learning (tune on violins and flute, the chord held below);
- **our GPT**.

| Score | Real composer | Simple rule | Our GPT | Better is |
|---|--:|--:|--:|---|
| Tune kept | 1.000 | 1.000 | 0.949 | higher |
| Chord fit | 0.749 | 0.881 | 0.747 | closer to real |
| Silence | 0.122 | 0.010 | 0.134 | closer to real |
| Notes per beat | 6.79 | 4.85 | 7.80 | closer to real |
| Strings | 0.711 | 0.675 | 0.720 | closer to real |
| Brass | 0.047 | 0.000 | 0.038 | closer to real |
| Winds | 0.242 | 0.325 | 0.242 | closer to real |

Test loss: **0.981**. The model keeps 95% of the tune and is close to the real composers on almost every score: how busy it is, how often it pauses and which instruments play. The simple rule keeps the tune perfectly, but it never rests, it is emptier and it has no brass.

## From a song to the orchestra

1. **Separate** the singer from the band (*Demucs*, pretrained).
2. **Hear the notes** of both (*Basic Pitch*, Spotify, pretrained). For the singer we keep the loudest voice, without overtones.
3. **Find** the beats and one chord per bar (*librosa*).
4. **Arrange**: flute = the melody, with the singer's own timing and loudness; strings = held chords; harp = the band's notes; **our GPT** = the rest of the orchestra. It writes **16 versions of every 2 bars, and we keep the one most like the song's band**.
5. **Play** it with recorded instruments in a concert-hall echo (*FluidSynth*).

Only the GPT was trained by us. The other parts are pretrained tools or simple rules.

**What we learned by listening, one change at a time:**

| We heard | Cause | Fix |
|---|---|---|
| Instruments playing alone, "all over the place" | Every part of the song had its own lead instrument | One lead: the singer |
| Small pauses between chords | The strings let go every 2 beats | Hold the notes that stay the same |
| The melody jumping octaves | We took the *highest* note, often an overtone of the voice | Take the *loudest* voice (31 big leaps became 1) |
| A background that ignored the song | The model only knew the chords | 16 versions, keep the one most like the band |
| A sound that hurts the ears | 82% of the oboe's sound is at 1–2 kHz | A flute (8%) |

**Songs tried:** *Someone You Loved* (best result: slow, one clear voice, calm background), *Another Love* (slow and clear) and *Espresso* (harder: fast singing, and chords we probably detect wrongly).

## Limitations

- **The song needs one clear singer**, because the melody comes only from the voice. About **15–20% of the sung notes are missed** in our test songs.
- **Only major and minor chords, one per bar.** Wrong chords make everything behind the singer sound wrong.
- **A steady 4/4 beat.** Waltzes and changing tempos drift off the grid.
- **It is an arrangement, not a new composition**: no developing themes and no planned build-up or ending. It writes 2 bars at a time and remembers about the last 2 bars only.
- **Small and briefly trained:** 3.47 M parameters, about 80 minutes, still improving.
- **Evaluation limits.** The scores measure the model on classical music, where it sees the real bars before each excerpt, which makes it a little easier. A song has no correct orchestra version, so we chose by ear, mostly with one listener and two songs. Scores and ears can disagree: another melody detector (CREPE) scored better (0.75 against 0.61–0.67) but sounded worse.

## Copyright

The songs belong to their artists and labels, and they were used only as short excerpts for this university project. The `songs/` and `output/` folders, the trained weights and the notebook with its audio are **not published**. They are in `orchestra_extras.zip`, which is available from William on request. The Mozart test renders (real composer, our model, simple rule) contain no copyrighted songs and could be shown in the presentation.

## On the website

The site plays the Orchestra GPT's examples on the jazz, metal and pop demo clips → classical. For the site the model was rebuilt from `orchestra/` (`orchestra data`, `orchestra train`: 3 min 20 s on an RTX 3080, the same size chosen) and the unchanged pipeline was run with `scripts/build_orchestra_demo.py`. The rebuild scores close to the original on the same test: tune kept 0.97 (0.95), chord fit 0.75 (0.75), silence 0.13 (0.13), notes per beat 8.26 (7.80), test loss 1.031 (0.981). The classical clip is skipped because it is already classical. The jazz clip has no singer, so the pipeline follows its lead instrument, which Basic Pitch hears less well (21 melody notes, against 66 in the pop clip). The examples follow their own clip's harmony: the chroma of each output is closer to its own source (0.78–0.81) than to the other clips (0.58–0.65).
