# Style-transfer VAE (classical, pop, metal, jazz)

The VAE track. It takes a clip, separates *what is played* from *how it sounds*,
and decodes it with another genre's style. `v2` (the default) is trained on pairs: a clip and the
same notes re-played on the other genre's instruments.

```
               +-> content encoder -> z_c (32 numbers every ~46 ms) -+
audio -> mel --+                                                     +-> decoder -> mel -> vocoder -> audio
               +-> style encoder ---> z_s (32 numbers per window) ---+

transfer:  z_s' = (1 - strength) * z_s + strength * target_style
           target_style = the genre's average, or (--example k) the style of one real training piece
loss:      L1(target, output) + beta * KL + gamma * CrossEntropy(genre from z_s)
           target = the input itself, or (paired training) the same notes on the other genre's
           instruments, with z_s taken from that target
```

## Setup

```bash
pip install -r requirements.txt     # or use an env that already has torch + torchaudio
```

Only whoever builds the dataset needs FluidSynth **2.6.2**:

- **macOS / Linux:** `conda create -n mindscape-synth -c conda-forge fluidsynth=2.6.2`.
  It is found automatically; you don't need to activate it.
- **Windows** (not on conda-forge, and untested by us): download
  `fluidsynth-v2.6.2-win10-x64-cpp11.zip` from the
  [FluidSynth releases](https://github.com/FluidSynth/fluidsynth/releases), unzip it and set
  `FLUIDSYNTH` to the full path of `fluidsynth.exe`.

The soundfont (FluidR3_GM, MIT licence) downloads and is checksum-verified automatically.

For good-sounding output, download the BigVGAN vocoder (489 MB, MIT licence, pinned and
checksum-verified, stored in `data/models/`). Without it everything falls back to Griffin-Lim:

```bash
python -m vae.vocoder --download
```

## Run it

```bash
cd model
python -m unittest                  # tests
python -m vae.prepare               # build the dataset (~20 min + ~1.6 GB of downloads)
python -m vae.probe                 # train the independent genre judge
python -m vae.train --name g4_s0 --pair 0.5     # ~8 min on an M5 Pro
python -m vae.evaluate --name g4_s0             # metrics and example WAVs in runs/g4_s0/eval_val/
python -m vae.probe --robust                    # second, blur-robust judge (optional)
python -m vae.judges --names g4_s0 g4_s1        # rebuild ceilings + both judges -> eval_val/judges.json
python -m vae.transfer song.mp3 --to jazz --example 0 --checkpoint runs/g4_s0/best.pt --out styled.wav
```

All four genres are the default. `VAE_GENRES=classical,pop` in front of any command uses the
two-genre data, judge and runs (`v1`, `v2`) instead. Each genre set has its own data folder
(`data/processed*`) and judge (`runs/probe*.pt`). `runs/g4_pipeline.sh` runs the whole
four-genre pipeline; its evaluation rule was written down first in `runs/g4_plan.txt`.

Every setting in `TrainConfig` is a flag, e.g. `--beta 0.05 --content-dim 16`.
`--beta 0 --gamma 0` gives the plain autoencoder; `--pair 0` gives v1 (reconstruction only).
`python -m vae.train --add-examples runs/X/best.pt` adds example styles to an older checkpoint.

To hear inputs and outputs side by side: `python runs/listen/make_listen.py`, then open
`runs/listen/index.html`.

Tune on the validation split. The four-genre runs were scored on `--split test` once, on 2026-12-10; the two-genre runs never were.

### Export for the website

The site runs this VAE in the browser. `vae.export_web` writes two ONNX graphs (opset 17, dynamic
batch) and the metadata the JavaScript port needs:
- normalisation;
- centroids and example styles;
- the sparse Slaney mel filterbank;
- STFT and window constants;
- a 2-D PCA of the style space;
- the checkpoint's sha256.

It also checks ONNX Runtime against PyTorch (max abs error < 1e-4).

```bash
python -m vae.export_web --checkpoint runs/demo/best.pt --out ../site/models/vae
```

`runs/demo/best.pt` is the four-genre checkpoint the site and the model server use (not in git; the
server and the Colab notebook expect it there). If a download unpacked it into a folder, zip that
folder back: a torch checkpoint is a zip of `best/data.pkl`, `best/data/…`. The notebook does this
for you. `scripts/parity/vae_parity.py` then checks the JavaScript mel, transfer and vocoder
against this package. On a 29 s clip, the mel error was 7e-4 and the transfer error 4e-5.

## Files

| File | What it does |
|---|---|
| `vae/prepare.py` | Download, de-duplicate, split by piece, render, build references and training pairs, cache mels |
| `vae/midi.py`, `vae/render.py` | Read MIDI and render it with FluidSynth |
| `vae/split.py` | Keep related pieces in the same split |
| `vae/audio.py` | Mels (same formula as BigVGAN), Griffin-Lim, chroma |
| `vae/dataset.py` | Genre-balanced random 3 s crops |
| `vae/networks.py`, `vae/losses.py` | The VAE and its three losses |
| `vae/train.py`, `vae/transfer.py` | Training and inference |
| `vae/vocoder.py`, `third_party/bigvgan/` | Mel -> audio: BigVGAN v2 (vendored inference code, imports adjusted) or Griffin-Lim |
| `vae/baselines.py`, `vae/probe.py`, `vae/evaluate.py` | Evaluation |
| `vae/judges.py` | Rebuild ceilings and the blur-robust second judge |
| `vae/export_web.py` | ONNX + `vae_meta.json` for the website (`site/models/vae/`) |

`data/` and `runs/` are ignored by git.

## Data

| | classical | pop | metal | jazz |
|---|--:|--:|--:|--:|
| Source | MusicNet MIDI | Kaggle music_midi_dataset | metal-midi.grahamdowney.com | Lakh MIDI, Jazz in both Tagtraum and AllMusic labels |
| Files -> unique pieces | 330 -> 304 | 51 -> 49 | 155 -> 153 | 64 -> 63 |
| Train / val / test pieces | 212 / 46 / 46 | 35 / 7 / 7 | 107 / 23 / 23 | 45 / 9 / 9 |
| Train minutes after augmentation | 215 | 186 | 212 | 174 |

The first three sources are the ones suggested in the course brief. The diffusion track uses
GTZAN audio instead; the two tracks do not share data.

- **All audio is synthesised from MIDI. MusicNet's real recordings are not used.**
- All genres use one synth and soundfont. Each piece keeps its own instruments.
- Simplifications: constant note velocity; sustain pedal, pitch bend and other controllers
  are dropped; classical is a 60 s and metal a 120 s excerpt from the middle of each piece.
- Pieces of one composition and near-duplicates never cross splits. Only train is transposed.
- A sampled rebuild on Linux x86-64 matched the Mac to within float16 rounding (largest
  difference 0.008 in log-mel), but not bit for bit. For identical files, share `data/processed/`.
- The pop, metal and jazz MIDIs are arrangements of copyrighted songs: don't publish them or their renders.

## Metrics

| Metric | Meaning | Watch out for |
|---|---|---|
| `probe` | P(target genre) from an independent judge (89.5% validation accuracy) | Reconstruction alone raises P(pop) from 0.15 to about 0.43, so compare with strength 0 |
| `chroma` | Are the notes the input's? Unrelated pieces score 0.04 | Changing instruments alone lowers it to about 0.7 |
| `ref_error` | Distance to the nearest of 5 re-instrumentations of the same notes | Rewards blur: an average of the references scores better than a real one. Don't tune on it |

The judge cannot see static tone colour and has a "not music" answer, so noise with a
genre's tone colour scores 0.00.

References re-play a piece with the instrument line-ups of five real training pieces of
the target genre. Drums are removed for classical and never invented for pop. Training pairs
are made the same way (two line-ups per training file), so v2 has seen this *kind* of target,
but never these validation notes.

## Results (validation, strength 1.0, VAE rows are means of two seeds)

### Four genres (added 2026-12-09/10)

Headline: mean over the 12 directions of harmonic_mean(probe, chroma), one real piece's style.
The rule and the second judge's pass/fail checks are in `runs/g4_plan.txt`; the full tables are
in `runs/g4_judges.log` and the methodology doc.

| | First judge (pre-registered) | Blur-robust judge (post hoc) |
|---|--:|--:|
| Unchanged input | 0.180 | 0.182 |
| EQ matching | 0.237 | 0.221 |
| `g4` (v2 recipe, 6000 steps) | 0.349 | 0.449 |
| `g4L` (18000 steps, exploratory) | 0.381 | 0.468 |
| References | 0.493 | 0.495 |

- With the first judge, toward classical fails (0.06-0.14 vs references 0.44-0.69). The cause is
  the decoder's blur: rebuilding a real classical clip with no genre change drops P(classical)
  from 0.73 to 0.18-0.32, and the references themselves, rebuilt, score only 0.08-0.11. The
  outputs sit at that ceiling (mean over all directions: output 0.34, rebuilt references 0.33).
- The blur-robust judge (same network and data, half of training clips blurred; it passed all five
  checks fixed in advance, the last narrowly) scores toward classical at 0.40-0.65 vs references
  0.51-0.73. Toward metal from jazz and pop stays weak (0.24-0.32 vs 0.40).
- Next step: a sharper decoder (e.g. an adversarial loss).

**Test split** (scored once on 2026-12-10, rule written first in `runs/g4_plan.txt`):

| | First judge | Blur-robust judge |
|---|--:|--:|
| Unchanged input | 0.143 | 0.161 |
| EQ matching | 0.209 | 0.194 |
| `g4` (6000 steps) | 0.352 | 0.433 |
| `g4L` (18000 steps) | 0.371 | 0.444 |
| References | 0.471 | 0.478 |

The 18000-step gain holds on test: +0.019 [0.005, 0.033] (first judge, bootstrap over pieces),
smaller than on validation (+0.032). The same pattern as validation: toward classical fails under
the first judge (0.03-0.09) and reaches 0.43-0.50 under the second (references 0.41-0.57).
`runs/g4L_s0/best.pt` is the recommended demo model (its two seeds score within 0.013 on test).

### v2: paired training (added 2026-12-08)

| | classical -> pop | | | pop -> classical | | |
|---|--:|--:|--:|--:|--:|--:|
| Method | probe | chroma | ref_error | probe | chroma | ref_error |
| Unchanged input | 0.15 | 1.00 | 0.94 | 0.02 | 1.00 | 1.07 |
| EQ matching | 0.55 | 0.58 | 1.30 | 0.00 | 0.60 | 1.12 |
| v1 (reconstruction only) | 0.84 | 0.60 | 0.90 | 0.07 | 0.66 | 0.86 |
| v1 + one real piece's style | 0.84 | 0.60 | 0.90 | 0.07 | 0.66 | 0.87 |
| v2, average style | 0.89 | 0.58 | 0.84 | 0.26 | 0.62 | 0.74 |
| **v2, one real piece's style** | **0.88** | **0.58** | **0.87** | **0.62** | **0.61** | **0.68** |
| References | 0.75 | 0.70 | 0.85 | 0.84 | 0.72 | 0.63 |

- **Pair rate** (share of training examples that are pairs) was chosen by the same rule as beta,
  written down before scoring (`runs/paired_plan.txt`). 0.5 and 0.8 tied (0.538 each; seeds
  differ more than rates), so 0.5 was kept because it preserves notes slightly better.
- **One real piece's style** was found *after* seeing those results: the genre average mixes
  many instrument line-ups and sounds like none of them. Gain over v2's average style in
  pop -> classical: +0.35 [0.20, 0.50] (seed 0) and +0.37 [0.22, 0.54] (seed 1). It does
  nothing for v1, so it only helps once the decoder has learned to change instruments.
  Choosing it on validation means validation is now slightly optimistic; the test split is
  still unscored.
- Pop -> classical has only 7 validation pieces.
- `v2` = `runs/p05_s0`. Evaluation picks a different example piece for each clip, from 8 per genre.

### v1: reconstruction only

Classical -> pop (46 pieces)

| Method | probe | chroma | ref_error |
|---|--:|--:|--:|
| Unchanged input | 0.15 | 1.00 | 0.94 |
| EQ matching (no learning) | 0.55 | 0.58 | 1.30 |
| VAE at strength 0 (reconstruction, beta 0.10) | 0.43 | 0.64 | 0.92 |
| Plain autoencoder (one seed) | 0.79 | 0.61 | 0.99 |
| VAE beta 0.01 | 0.83 | 0.63 | 0.97 |
| VAE beta 0.05 | 0.84 | 0.66 | 0.91 |
| **VAE beta 0.10 (v1)** | **0.84** | **0.60** | **0.90** |
| References | 0.75 | 0.70 | 0.85 |

Pop -> classical (7 pieces)

| Method | probe | chroma | ref_error |
|---|--:|--:|--:|
| Unchanged input | 0.02 | 1.00 | 1.07 |
| EQ matching (no learning) | 0.00 | 0.60 | 1.12 |
| VAE at strength 0 (reconstruction, beta 0.10) | 0.00 | 0.66 | 1.03 |
| Plain autoencoder (one seed) | 0.00 | 0.64 | 1.00 |
| VAE beta 0.01 | 0.00 | 0.63 | 0.97 |
| VAE beta 0.05 | 0.03 | 0.68 | 0.88 |
| **VAE beta 0.10 (v1)** | **0.07** | **0.66** | **0.86** |
| References | 0.84 | 0.72 | 0.63 |

**How beta was chosen.** The rule was fixed before scoring: mean over both directions and
two seeds of the harmonic mean of probe and chroma. Scores were 0.361 (0.01), 0.394 (0.05)
and 0.411 (0.10). The winner costs some note preservation in classical -> pop (0.66 -> 0.60);
`runs/v1_beta005` is the alternative.

## What works and what doesn't

- **Classical -> pop works partly.** The judge moves well beyond both EQ and reconstruction,
  but the output is not significantly closer to the references than the unchanged input.
- **Pop -> classical failed in v1** (paired training in v2 is the fix). It needs two changes
  at once, and v1 makes neither:

  | Change made to the pop input | P(classical) |
  |---|--:|
  | none | 0.02 |
  | remove drums only | 0.13 |
  | swap instruments only | 0.17 |
  | **both** | **0.84** |
  | VAE (beta 0.10) | 0.07 |

- **Synthetic training data**, so expect weaker results on real recordings.
- **Seven pop validation pieces**, so that direction's numbers are rough.
- **Vocoders.** Scores use Griffin-Lim, so every run is comparable; it sounds phasey.
  Listening examples and `vae.transfer` use BigVGAN v2 when downloaded. Its picture error is
  no lower than Griffin-Lim's (Griffin-Lim's flaw is phase, which a mel can't show), so judge
  it by ear. BigVGAN was trained partly on MusicNet recordings: disclose that.
