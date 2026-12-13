# Mindscape: changing the genre of a recording while keeping the tune

**Project report** · Advanced AI · Group Project II, *Exploring Style Transfer in Music Generation* · IE University · December 2026

Live site: <https://dvelascoherruzo.github.io/Mindscape-genre-transfer/> · Code: this repository · Presentation: the team's Canva deck

> **Before submitting, the team fills in** (search for "To complete"): the authors and contributions (§13), the ACE-Step LoRA training data and settings (§3.2, §5.5), and the ACE-Step and MusicGen results from their notebooks. They are not stored with the files this report was written from, and the report does not guess them. The whole project on one page: [`PROJECT_OVERVIEW.md`](PROJECT_OVERVIEW.md). Paste-ready sections for the team's written document, in its order, are in [`team-document/`](team-document/). A map of all documents: [`README.md`](README.md).

---

## Abstract

We built a system that moves a piece of music into another genre while keeping its melody and structure. We built it four ways:

1. **VAE**, a content/style variational autoencoder on log-mel spectrograms that we designed and trained from scratch (8.05 M parameters). It runs in the browser.
2. **ACE-Step 1.5**, an open latent diffusion transformer, used through its *Cover* task and fine-tuned by the team with genre LoRA adapters.
3. **MusicGen-Melody**, an autoregressive transformer that re-plays the input's chromagram in the genre a text prompt asks for.
4. **Orchestra GPT**, which turns a pop song into a classical orchestra arrangement: pretrained tools read the singer, chords and band, and a GPT-2 we trained from scratch on 986 orchestral MIDI pieces (3.47 M parameters) writes the orchestra around the melody (§4.5).

The first three work on sound and share four genres (classical, jazz, metal, pop). The orchestra GPT works on notes and does one direction, a song with a melody → orchestra. Together they cover the families of generative model in the course: a variational autoencoder (sessions 10–11), a latent diffusion model (session 23) and autoregressive transformers (sessions 17 and 21), one used as released and one trained by us. The report follows the brief's roadmap for each of them in turn (§1.3).

Transfer has two goals that pull against each other, so we measure both against a floor and a ceiling:

- **VAE, held-out pieces (synthesised audio):** it closes most of the gap between the unchanged input and re-instrumented references. On the test split, the combined score is 0.371 against 0.143 for the unchanged input and 0.471 for the references.
- **Orchestra GPT, unseen classical music:** it keeps 95% of the tune and matches the real composers on chord fit (0.747 vs 0.749), silence and instrument balance, where a simple rule is too tidy.
- **ACE-Step + LoRA and MusicGen:** evaluated in the team's notebooks (to complete). Their example renders are on the site.

The static website runs the VAE in the visitor's browser and plays the team's ACE-Step, MusicGen and Orchestra GPT examples; nothing is uploaded.

---

## Contents

1. [Introduction](#1-introduction)
2. [Literature review](#2-literature-review)
3. [Data collection and preprocessing](#3-data-collection-and-preprocessing)
4. [Architectures: explored and chosen](#4-architectures-explored-and-chosen)
5. [Training and hyperparameter experiments](#5-training-and-hyperparameter-experiments)
6. [Style embeddings](#6-style-embeddings)
7. [The transfer mechanism](#7-the-transfer-mechanism)
8. [Evaluation and findings](#8-evaluation-and-findings)
9. [The system and codebase](#9-the-system-and-codebase)
10. [Ethical considerations](#10-ethical-considerations)
11. [Limitations and future work](#11-limitations-and-future-work)
12. [Conclusion](#12-conclusion)
13. [Team and contributions](#13-team-and-contributions)
14. [References](#14-references)
- [Appendix A: ACE-Step Cover sweep, all runs](#appendix-a-ace-step-cover-sweep-all-runs)
- [Appendix B: Reproducing the results](#appendix-b-reproducing-the-results)

---

## 1. Introduction

### 1.1 Objective

The brief asks for "a deep learning-based system that can transfer the style of one piece of music onto another while maintaining structural and melodic coherence", built by extracting "the underlying musical elements that define a particular style". We read *style* as **genre**. The user picks a target genre and a strength; the system returns the same piece in that genre.

### 1.2 What changes and what must stay

A genre is more than a sound. It combines **timbre** (instruments, production), **composition** (harmony, rhythm patterns, form) and **performance** (articulation, swing, dynamics). The literature finds that most audio methods mainly change timbre (§2). What must survive is what makes the piece recognisable: its melody, harmony over time and structure.

This gives the central trade-off of the project: **the stronger the change, the less of the piece survives.** Every method we use has a control for this, and we expose it as one control with three presets: *Subtle*, *Balanced* and *Bold*.

### 1.3 The brief, mapped to this report

The brief's roadmap applies to each of the three audio models, so every section covers them in turn.

| Brief roadmap item | VAE | ACE-Step 1.5 + LoRA | MusicGen-Melody |
|---|---|---|---|
| Collect and preprocess a MIDI/audio dataset | §3.1 | §3.2 | §3.3 (pretrained; preprocessing of the input) |
| Explore and evaluate architectures; choose or design one | §4.2 (designed by us) | §4.3 (selected) | §4.4 (comparison) |
| Train the selected model | §5.2 (from scratch) | §5.5 (LoRA fine-tuning) | Not trained by us (§3.3) |
| Experiment with hyperparameters and techniques | §5.2 | §5.4 | §5.6 |
| Extract style embeddings | §6.1 | §6.2 | §6.3 |
| Apply the extracted style to other compositions | §7 | §7 | §7 |
| Evaluate | §8.2, §8.3 | §5.4, §8.3 | §5.6, §8.3 |
| Code | `model/vae/`, `site/js/vae/` | `server/backends/acestep.py` | `server/backends/musicgen.py` |

The fourth approach, the orchestra GPT, follows the same roadmap in §4.5 (data, model choice, training, evaluation); its code is `orchestra/`.

Shared by all:
- the literature review: §2, with the full review in [`LITERATURE_REVIEW.md`](literature/LITERATURE_REVIEW.md) (84 references);
- the judges and metrics: §5.3, §6.4 and §8.1;
- the system: §9;
- ethical considerations: §10;
- the deliverables: this report, this repository, and the presentation (in the team's Canva), together with the live site.

### 1.4 Four approaches, three families from the course

| | VAE | ACE-Step 1.5 + LoRA | MusicGen-Melody |
|---|---|---|---|
| Family (course notebooks) | Variational autoencoder (sessions 10–11) | Latent diffusion (session 23); fine-tuning a pretrained model (sessions 4 and 23) | Autoregressive transformer, a GPT (sessions 17 and 21) |
| What we did | Designed and trained it from scratch | Fine-tuned it with LoRA; measured its Cover settings | Used it as released; chose the conditioning and guidance; fixed a library bug |
| Size | 8.05 M parameters | ≈2 B (denoiser) + audio VAE + text encoder | ≈1.5 B (transformer) + EnCodec + T5 |
| Works on | Log-mel spectrograms, 44.1 kHz | Latents: 64 numbers, 25 per second (48 kHz stereo) | EnCodec tokens: 4 streams, 50 per second (32 kHz) |
| Data | 569 MIDI pieces rendered to audio (§3.1) | Pretrained by its authors; LoRA on GTZAN clips (§3.2) | Pretrained by Meta on ≈20,000 h of licensed music (§3.3) |
| What keeps the piece | The content code `z_c` | Starting from a noised copy of the source | The upload's chromagram |
| Where the style lives | The style code `z_s`, extracted from audio | Caption embedding + LoRA weights | Caption embedding |
| Strength control | Style mix *s* | `cover_noise_strength` | Classifier-free guidance |
| Runs | Live in the browser (site), or on the server | On a GPU (team notebooks, our server); the site plays the team's renders | On a GPU (team notebooks, our server); the site plays the team's renders |

The **orchestra GPT** is a fourth approach in the autoregressive family: a GPT-2 (4 layers, width 256, 3.47 M parameters) that we trained from scratch on symbolic music tokens, self-supervised from classical scores (§4.5).

We explain each model through the course notebook it extends:
- the VAE is the Fashion-MNIST VAE of sessions 10–11, split into two latents (§4.2);
- ACE-Step is a latent diffusion pipeline like the Stable Diffusion one of session 23, and its LoRA is the fine-tuning route that notebook ends on (§4.3);
- MusicGen is the mini-GPT of sessions 17 and 21, with audio tokens in place of words (§4.4);
- the orchestra GPT is the same mini-GPT, with note tokens in place of words, trained by us (§4.5).

---

## 2. Literature review

The full review is [`LITERATURE_REVIEW.md`](literature/LITERATURE_REVIEW.md) (84 references; an extended version has 157). It covers the architectures behind current systems, five families of transfer technique, style embeddings, fine-tuning, content preservation and evaluation. Five findings shaped our design:

1. **Genre is timbre plus composition plus performance, and most audio methods mainly change timbre.** Per-domain autoencoders (e.g. the universal music translation network; Mor et al., 2019) re-render the same notes with another sound. This made a mel-spectrogram autoencoder the natural model to build ourselves.
2. **Strength is the central variable.** Partial-noising methods (SDEdit; Meng et al., 2022) start the generator from a noised copy of the input: the more noise, the more change and the less preservation. Open 2026 models expose this as "cover" or "audio-to-audio" modes.
3. **Open music models converged on latent diffusion transformers with flow objectives** (ACE-Step 1.5; Gong et al., 2026). Their transfer modes are documented mainly by their vendors, so measuring them is a contribution in itself.
4. **Style embeddings** range from hand-crafted descriptors to self-supervised encoders such as CLAP (Wu et al., 2023) and to weight-space adapters such as LoRA (Hu et al., 2022). They are well studied for classification but rarely used to control a transfer.
5. **No benchmark exists for audio genre transfer.** The review recommends reporting a trade-off between style reached and content kept, measured by independent embedding-based judges, rather than one number.

Our design follows these points: one model we train from scratch (finding 1), one fine-tuned diffusion model with a strength control (2–4), one melody-conditioned generator as a comparison, and a two-axis evaluation with independent judges (5).

---

## 3. Data collection and preprocessing

Each model needs different data:
- **The VAE** is trained from scratch on MIDI rendered to audio (§3.1).
- **ACE-Step** arrives pretrained; the team fine-tunes it on real recordings (§3.2).
- **MusicGen** is used as released, so its data work is preprocessing the input (§3.3).

All three are compared on the same real recordings (§3.4).

### 3.1 VAE: training data (MIDI)

The first three sources are those suggested in the course brief; jazz was added from the Lakh MIDI dataset.

| | Classical | Pop | Metal | Jazz |
|---|---|---|---|---|
| Source | MusicNet MIDI (Thickstun et al., 2017) | Kaggle *music_midi_dataset* | metal-midi.grahamdowney.com | Lakh MIDI (Raffel, 2016): songs that both the Tagtraum (Schreiber, 2015) and AllMusic labels call Jazz |
| Files → unique pieces | 330 → 304 | 51 → 49 | 155 → 153 | 64 → 63 |
| Train / validation / test pieces | 212 / 46 / 46 | 35 / 7 / 7 | 107 / 23 / 23 | 45 / 9 / 9 |
| Training minutes after augmentation | 215 | 186 | 212 | 174 |

**Preprocessing** (`python -m vae.prepare`, deterministic for a given seed; about 20 minutes and 1.6 GB of downloads):

1. **Download and de-duplicate.** Files are hashed, and near-duplicates and different arrangements of one composition are grouped.
2. **Split by piece.** Pieces of one composition and near-duplicates never cross splits (`split.py`), so the validation and test sets are genuinely unseen music.
3. **Simplify the MIDI.** Note velocity is set constant; the sustain pedal, pitch bend and other controllers are dropped. Classical uses a 60 s excerpt and metal a 120 s excerpt from the middle of each piece.
4. **Render** every piece with one synthesiser and soundfont (FluidSynth 2.6.2, FluidR3_GM). Each piece keeps its own instruments, so genres differ in instrumentation, not in synthesiser.
5. **Augment** the training split only, by transposition.
6. **Build references and training pairs.** For evaluation, each validation piece is re-played with the instrument line-ups of five real training pieces of the target genre. Drums are removed for classical and never invented for pop. Training pairs are made the same way (two line-ups per training file): the same notes on another genre's instruments.
7. **Compute features.** Log-mel spectrograms at 44.1 kHz with a 2048-point FFT, hop 512 and 128 Slaney mel bands. These are exactly the settings of the BigVGAN v2 vocoder (Lee et al., 2023), so it can be swapped in without retraining. Training uses genre-balanced random crops of 256 frames (2.97 s).

**Known limits of this data.** All audio is synthesised from MIDI, and MusicNet's real recordings are not used, so a domain gap to real recordings is expected (§8.3). Pop has only 7 validation pieces. A rebuild on Linux matched the Mac to within float16 rounding but not bit for bit.

### 3.2 ACE-Step 1.5 + LoRA: fine-tuning data (audio)

**Pretraining is not ours.** ACE-Step arrives pretrained by its authors (Gong et al., 2026), and we do not repeat that step.

**The LoRA training data.** What the team trains are the LoRA adapters (§5.5). They are trained on real recordings from the **GTZAN** genre collection (Tzanetakis & Cook, 2002): 30 s clips at 22.05 kHz, 100 per genre. The VAE and the diffusion track share no training data.

**How ACE-Step's trainer prepares the data** (the tutorial `docs/en/LoRA_Training_Tutorial.md` in the ACE-Step repository):
- **Input:** each clip comes with a caption, plus optional metadata (tempo, key, time signature) in a text or JSON file.
- **One-off preprocessing:**
  - every clip is resampled to 48 kHz stereo;
  - the clip is encoded by the model's own audio VAE into latents (64 numbers, 25 times a second);
  - the caption is encoded by the text encoder.
- **Training** runs on these saved tensors, never on raw audio. The frozen parts of the model are therefore computed only once.

> **To complete (ACE-Step track):** which GTZAN clips (how many per genre) trained the adapters, how they were captioned, and any extra preprocessing (trimming, vocal removal). Keep the evaluation clips in §3.4 out of the training set, or say that they overlap.

### 3.3 MusicGen-Melody: no training data of ours

**Its data.** MusicGen is used as Meta released it, trained on about 20,000 hours of licensed music (Copet et al., 2023). We collect no data for it.

**What we prepare: the input.** Our server (`server/backends/musicgen.py`, using the `transformers` library) prepares each upload in three steps:

1. **Audio.** Mix to mono, resample to 32 kHz and keep the first 30 s.
2. **Melody.** Compute a 12-bin chromagram, the energy of each pitch class over time. Keep only the strongest pitch class in each frame: a one-hot "melody" that carries the notes but not the texture of the recording. The library can compute it after removing drums and bass with Demucs; we pass the full mix.
3. **Text.** Encode the genre caption with a T5 text encoder.

### 3.4 Evaluation and demo set (real recordings)

To compare all three models on identical inputs, we use **four GTZAN source excerpts** (29 s, one per genre). Each is sent to the three other genres, giving **12 transfer directions per model**, plus **four GTZAN reference clips**: real pieces of each target genre, used as the ceiling for "sounds like the genre". The team rendered the ACE-Step and MusicGen outputs on a GPU. We rendered the VAE outputs with the trained checkpoint, using the same Griffin-Lim vocoder as the browser. `scripts/build_demo.py` encodes everything to MP3 and computes the metrics (`site/demo/metrics.json`).

One clip per direction is enough to illustrate but not to test significance; we say so wherever these numbers appear.

### 3.5 Licence log

| Data or model | Licence / status | How we use it |
|---|---|---|
| MusicNet MIDI | CC BY 4.0 | VAE training; renders not published |
| Kaggle pop MIDI, metal-midi, Lakh jazz MIDI | Arrangements of copyrighted songs | VAE training only; never published, not even as renders |
| GTZAN | Research collection; rights stay with the rights holders | LoRA training (§3.2); 8 excerpts published in the gallery for non-commercial teaching and research, with credit and takedown on request |
| FluidR3_GM soundfont | MIT | Rendering the VAE's training audio |
| ACE-Step 1.5 | MIT (code and weights) | Fine-tuned with LoRA; rendered by the team on a GPU |
| MusicGen-Melody | Code MIT; weights CC BY-NC 4.0 (non-commercial) | Run as released, non-commercially |
| drengskapur/midi-classical-music | MIT | Orchestra GPT training (§4.5) |
| Demucs; Basic Pitch | MIT; Apache-2.0 | Orchestra GPT song reading (pretrained) |
| Three commercial pop songs | Copyrighted | Short excerpts to test the orchestra GPT; songs and outputs never published |

---

## 4. Architectures: explored and chosen

### 4.1 Candidates

| Family | Candidate | Decision |
|---|---|---|
| Autoencoder per genre on mel-spectrograms | Shared encoder + one decoder per genre (Mor et al., 2019 style) | **Evolved into the content/style VAE** (§4.2): one decoder conditioned on a style code instead of one decoder per genre, so styles can be interpolated and new genres added without new decoders |
| Waveform VAE | RAVE (Caillon & Esling, 2021) | Rejected: days to weeks of training per genre, and it works best on single-instrument audio, not full mixes (plan §2) |
| Latent diffusion / flow transformer | **ACE-Step 1.5** (MIT); Stable Audio 3 / Open 1.0 | **ACE-Step 1.5 chosen**: MIT licence, a documented *Cover* task with a strength control, LoRA fine-tuning support, and it fits a consumer GPU (§4.3). Stable Audio 3 audio-to-audio was the backup; one primary model kept the team from splitting across four |
| Autoregressive codec-token transformer | **MusicGen-Melody** (Copet et al., 2023) | **Chosen as the comparison**: it conditions on the input's melody (chromagram), a different transfer principle from Cover (§4.4) |
| Symbolic (MIDI) generation | A transformer that writes new parts from a melody and chords | **Built as the orchestra GPT** (§4.5): it changes the composition and the instruments completely, for one direction (pop → orchestra) |

### 4.2 VAE (designed and trained by us)

```
               ┌─► content encoder ─► z_c (32 numbers every ~46 ms) ─┐
audio ─► mel ──┤                                                     ├─► decoder ─► mel ─► vocoder ─► audio
               └─► style encoder ───► z_s (32 numbers per window) ───┘
                                       └─► genre classifier (training only)

transfer:  z_s' = (1 − s)·z_s + s·target      target = one real training piece's style (or the genre average)
loss:      L1(target, output) + β·KL + γ·CrossEntropy(genre from z_s)
```

The model separates **what is played** (content) from **how it sounds** (style). Three design choices force that separation:

- **The content encoder cannot carry tone colour.** It subtracts each mel band's mean over time and uses instance normalisation (Ulyanov et al., 2016), which remove the static spectral envelope that identifies instruments. Two stride-2 convolutions reduce 86 frames/s to 21.5 frames/s, giving 32 numbers every ~46 ms.
- **The style encoder cannot carry timing.** It pools its features over the whole window (mean and standard deviation), keeping how things sound but not when they happen, into 32 numbers.
- **The decoder gets tone colour back only from the style**, through FiLM layers (Perez et al., 2018), which set a per-channel gain and offset from `z_s`, plus a learned per-band bias for overall tone colour.

Both codes are variational (Kingma & Welling, 2014), and a linear classifier on `z_s` (weight γ) makes the style space organise by genre. With **paired training**, half of the examples ask the model to reconstruct the *same notes on another genre's instruments*, with `z_s` taken from that target. The model therefore learns to change instruments rather than only to copy its input.

| Setting | Value |
|---|---|
| Parameters | 8.05 M (width 256, 2 residual blocks per scale) |
| Codes | `z_c` 32 × 21.5/s; `z_s` 32 per window |
| Losses | L1 on normalised log-mel; β = 0.1 (KL, warmed up over 1500 steps); γ = 0.1 (genre cross-entropy) |
| Optimiser | AdamW, learning rate 3e-4, weight decay 1e-4, cosine decay to lr/20, gradient clipping at 5 |
| Batch and crops | 32 crops of 256 frames (2.97 s), genre-balanced |
| Training | 6000 steps (`g4`) or 18000 steps (`g4L`), pair rate 0.5, two seeds each (~8 min per 6000 steps on an Apple M5 Pro) |
| Vocoder | Griffin-Lim (Griffin & Lim, 1984; 64 iterations, used for all scores) or BigVGAN v2 (better sound, judged by ear) |

**Course link (sessions 10–11).** The course built a convolutional autoencoder on Fashion-MNIST, then turned it into a VAE:
- an encoder that outputs a mean and a log-variance;
- the reparameterisation trick `z = μ + σ·ε`, so gradients flow through the sampling;
- a loss of reconstruction plus the closed-form KL term.

Our VAE uses exactly these pieces, twice: once for `z_c` and once for `z_s`. The notebook's 2-D latent plot is coloured by labels the model never saw, and it inspired our style map (§6.1). We added what genre transfer needs: a time-pooled style encoder, FiLM conditioning, a genre classifier on `z_s` and paired training.

The notebook asks whether a VAE reconstructs better or worse than a plain autoencoder. Its answer is "usually somewhat blurrier": a VAE is a better generative model, not a better autoencoder, because the KL term competes with reconstruction. We ran the same comparison on music (§5.2). We met the blur as our main weakness (§5.3).

### 4.3 ACE-Step 1.5 + LoRA (selected model, fine-tuned by the team)

ACE-Step 1.5 (Gong et al., 2026; MIT licence) is a latent diffusion model for music (Rombach et al., 2022). Like the Stable Diffusion 1.5 pipeline in the session 23 notebook, it is three networks working together. We checked the figures below in the released configuration files:

| Part | In ACE-Step 1.5 turbo | Its job |
|---|---|---|
| Audio VAE ("Oobleck") | 48 kHz stereo ↔ latents of 64 numbers, 25 per second (1,920 audio samples per latent step) | Translates between audio and latent space; frozen |
| Text encoder | Qwen3-Embedding-0.6B | Turns the caption ("jazz, swing feel, saxophone…") into embeddings; frozen |
| Denoiser | Diffusion transformer (DiT; Peebles & Xie, 2023): 24 layers, width 2048, ≈2 B parameters | Removes noise from the latents step by step, reading the caption through attention |

It differs from the notebook's Stable Diffusion in three ways:
- **The denoiser is a transformer, not a U-Net.** The notebook names the same change in Stable Diffusion 3.
- **It is trained with flow matching** (Lipman et al., 2023). It predicts the velocity from data to noise, not the noise itself.
- **The *turbo* variant is distilled to 8 steps and runs without classifier-free guidance.** So the two settings the notebook explores, steps and guidance, are fixed here.

A separate language model plans lyrics and song structure for text-to-music generation. The Cover task does not use it.

**Cover, the transfer task.** Cover re-renders a source recording from a caption. It is the audio version of *image-to-image*, which the session 23 notebook describes as "encode an input image, add some noise, and regenerate it guided by a new prompt". Reading the code (§5.4) shows two strength parameters:
- `cover_noise_strength`: how close to the source the diffusion starts. 0 means pure noise; 1 means the source itself (SDEdit; Meng et al., 2022).
- `audio_cover_strength`: the fraction of steps that also see "semantic hints". These are the source's latents, quantised to coarse tokens and decoded back: they carry its structure without its sound.

**LoRA, the fine-tuning.** The transfer-learning notebook (session 4) reuses a pretrained network in two ways: as a frozen feature extractor, or by fine-tuning its weights. LoRA (Hu et al., 2022) is a third way, and the one the session 23 notebook names for diffusion models. Every original weight stays frozen, and the model learns a small low-rank update `ΔW = B·A` beside chosen layers.

In ACE-Step's trainer (`acestep/training/`):
- **Where the adapters go:** on the attention projections (query, key, value, output) of the DiT. The audio VAE and the text encoder stay frozen, as the notebook recommends.
- **Loss:** the model's own flow-matching loss. Take a clip's latents, mix them with noise at one of the turbo's 8 timesteps, and train the adapters so the DiT predicts the velocity (mean squared error).
- **Defaults:**
  - the configuration class uses rank 8 and alpha 16 (the training API uses 64 and 128), with dropout 0.1;
  - the tutorial's learning rate is 1e-4.

  The team's own values belong in §5.5.

Trained on genre clips, the adapters shift what a caption such as "jazz" means toward the team's jazz. The literature calls LoRA for audio-to-audio transfer promising but unevaluated (§2). We therefore report outputs with the LoRA (§8.3) and without it (§5.4). A controlled comparison at identical settings is our next step (§11).

### 4.4 MusicGen-Melody (comparison)

MusicGen (Copet et al., 2023) is a GPT for audio. In sessions 17 and 21 the course built a small GPT for wine reviews:
- a tokenizer turns text into token ids;
- a decoder-only transformer with a causal attention mask predicts the next token;
- generation samples one token at a time, with top-k or nucleus sampling.

MusicGen is the same recipe with audio tokens. We checked the figures below in the released configuration:

| Part | MusicGen-Melody (`facebook/musicgen-melody`) | Course equivalent |
|---|---|---|
| Tokenizer | EnCodec (Défossez et al., 2022): 32 kHz audio ↔ 4 streams ("codebooks") of tokens from a 2,048-entry vocabulary, 50 per second | The GPT-2 tokenizer |
| Transformer | Decoder-only, 48 layers, width 1536, 24 heads (≈1.5 B parameters), causal mask | The mini-GPT's transformer blocks |
| Text conditioning | T5-base encoder for the caption | The start prompt |
| Melody conditioning | 12-bin chromagram of the upload, strongest pitch class per frame (§3.3) | None |
| Decoding | Sampling token by token, with classifier-free guidance (default 3.0) | Top-k and nucleus sampling |

Three details matter for transfer:
- **The four codebooks are interleaved with a delay.** Each step predicts one token per codebook, so 30 s takes about 1,500 steps instead of 6,000.
- **The conditioning is a prefix.** In the melody model, the projected caption and chroma are placed in front of the audio tokens; the text-only MusicGen reads its text through cross-attention instead. The model then composes a *new performance*: its pitch content follows the chroma and its sound follows the caption. It does not edit the recording.
- **Classifier-free guidance is the strength control** (Ho & Salimans, 2022). The session 23 notebook explored it for images. At every step it mixes a conditioned and an unconditioned prediction, and higher values follow the conditioning (caption and melody) more closely.

Code MIT; weights CC BY-NC 4.0 (non-commercial).

### 4.5 Orchestra GPT (designed and trained by us)

*William. Full write-up: [`team-document/04_ORCHESTRA_GPT.md`](team-document/04_ORCHESTRA_GPT.md); code and notebook: `orchestra/`.*

**Idea.** There is no dataset of "pop song → orchestra version", but every orchestral score contains its own tune and chords. We take them out of real scores and train a GPT to write the orchestra back (self-supervised).

**Data.** 4,796 classical MIDI files (drengskapur/midi-classical-music, MIT); the 986 orchestral pieces are kept. Tune = the highest line; chords = the nearest major or minor chord every 2 beats. Pieces are cut into 2-bar examples and split by piece: 888 / 49 / 49 pieces, 61,158 / 2,751 / 3,728 examples. Notes become words (`pos4` when, `strings60` who and which note, `len4` how long); the model reads the 4 chords, the tune and the end of the previous bars, and writes the next 2 bars.

**Model choice.** GPT-2 trained from scratch; the size is chosen by successive halving on validation loss: four sizes to step 300 (tiny 3.093, deep 3.063, wide 2.793, big 2.840), the best two to step 900 (wide 2.153, big 2.148), then big (4 layers × 256, 3,470,592 parameters) to step 3000 (1.384). About 80 minutes on a laptop (Apple M3).

**Memory, and a shortcut we caught.** Continued training for 4,000 steps with the previous bars as memory lowered the validation loss to 0.862 (1.329 without memory). Training both tasks at once made the model copy its memory and ignore the tune: it kept 0.28 of the tune with the right tune and 0.21 with a wrong one. Tune first, then memory: 0.96 vs 0.22.

**Evaluation** (50 excerpts from unseen test pieces; same bars before, chords and tune for all three):

| | Real composer | Simple rule | Our GPT |
|---|--:|--:|--:|
| Tune kept | 1.000 | 1.000 | 0.949 |
| Chord fit | 0.749 | 0.881 | 0.747 |
| Silence | 0.122 | 0.010 | 0.134 |
| Notes per beat | 6.79 | 4.85 | 7.80 |
| Strings / brass / winds | 0.711 / 0.047 / 0.242 | 0.675 / 0.000 / 0.325 | 0.720 / 0.038 / 0.242 |

Test loss 0.981. Except for the tune, closer to the real composer is better: the GPT is close on every score, while the rule never rests and has no brass.

**From a song.** Demucs separates the singer; Basic Pitch transcribes notes (the loudest voice, without overtones); librosa finds beats and one chord per bar. A flute plays the melody, strings hold the chords, a harp plays the band's notes, and the GPT writes the rest, 16 candidates per 2 bars, keeping the one most like the band. FluidSynth renders it. Listening drove five fixes (one lead instrument, held notes, the loudest voice, 16 candidates, a flute instead of an oboe).

**Limits.** It needs one clear singer and misses 15–20% of the sung notes; it knows only major and minor chords on a 4/4 grid; it remembers about 2 bars. The test songs are copyrighted, so their outputs are not published.

**On the website.** The site plays its examples on the jazz, metal and pop demo clips → classical. For the site the model was rebuilt from `orchestra/` (`orchestra data`, `orchestra train`: 3 min 20 s on an RTX 3080, the same size chosen) and the unchanged pipeline was run with `scripts/build_orchestra_demo.py`. The rebuild scores close to the original on the same test: tune kept 0.97 (0.95), chord fit 0.75 (0.75), silence 0.13 (0.13), notes per beat 8.26 (7.80), test loss 1.031 (0.981). The jazz clip has no singer, so the pipeline follows its lead instrument (21 melody notes, against 66 for pop). Each example's chroma is closer to its own source (0.78–0.81) than to the other clips (0.58–0.65), so it follows the clip's harmony.

---

## 5. Training and hyperparameter experiments

### 5.1 Protocol

To avoid fooling ourselves with many runs and one small validation set:

- **Decision rules were written down before scoring** (`model/runs/paired_plan.txt`, `runs/g4_plan.txt`). The headline is the mean over directions (and two seeds) of the harmonic mean of the judge's P(target) and chroma similarity: it rewards only outputs that both change genre *and* keep the notes.
- **Tuning uses the validation split only.** The four-genre test split was scored **once**, on 2026-12-10. The two-genre runs were never scored on test.
- **Confidence intervals** are bootstrapped over pieces. Results found *after* looking at the data are labelled post hoc.
- **Baselines frame every number:** the unchanged input (floor), EQ matching (a no-learning timbre change), reconstruction at strength 0, and the references (ceiling).

### 5.2 VAE experiments

The VAE was developed on two genres (classical ↔ pop) and then extended to four.

| Experiment | Values | Result | Decision |
|---|---|---|---|
| **KL weight β** (v1, two genres, two seeds) | 0.01 / 0.05 / 0.10 | Headline 0.361 / 0.394 / 0.411 | β = 0.10. It costs some note preservation in classical → pop (chroma 0.66 → 0.60); β = 0.05 is the alternative |
| **Plain autoencoder vs VAE** (β = 0, γ = 0) | AE vs VAE β 0.10 | P(pop) 0.79 vs 0.84 in classical → pop; both fail pop → classical (0.00 vs 0.07) | VAE kept |
| **Why pop → classical failed** (diagnosis, no training) | Remove drums only / swap instruments only / both | P(classical) 0.13 / 0.17 / **0.84** (unchanged 0.02) | Two changes are needed at once, which reconstruction never asks for → **paired training (v2)** |
| **Pair rate** (v2) | 0.5 vs 0.8 | Tied at 0.538 (seeds differ more than rates) | 0.5: keeps notes slightly better |
| **Target style** (v2, post hoc) | Genre average vs one real piece's style | Pop → classical: **+0.35 [0.20, 0.50]** (seed 0), +0.37 [0.22, 0.54] (seed 1) | One real piece (the genre's medoid by default). The average mixes many line-ups and sounds like none of them |
| **Training length** (four genres) | 6000 vs 18000 steps | Validation +0.032; **test +0.019 [0.005, 0.033]** | 18000 steps (`g4L`) is the demo model |

Paired training was the decisive change. Pop → classical rose from 0.07 (v1) to 0.62 (v2 with one real piece's style), against 0.84 for the references:

| Two genres, validation | classical → pop: judge / chroma | pop → classical: judge / chroma |
|---|---|---|
| Unchanged input | 0.15 / 1.00 | 0.02 / 1.00 |
| EQ matching | 0.55 / 0.58 | 0.00 / 0.60 |
| v1 (reconstruction only) | 0.84 / 0.60 | 0.07 / 0.66 |
| **v2, one real piece's style** | **0.88 / 0.58** | **0.62 / 0.61** |
| References | 0.75 / 0.70 | 0.84 / 0.72 |

### 5.3 Building a judge we could trust

The genre judge is itself a model, and our first attempts failed in instructive ways:

- **A plain classifier rated noise with classical tone colour as P(classical) = 1.00.** The judge (`vae/probe.py`) was therefore redesigned so that it cannot see static tone colour (it removes each band's mean over time) and has an extra "not music" class learnt from noise. It reaches 89.5% validation accuracy. It is never used to train or steer the VAE.
- **Decoder blur hid classical.** Rebuilding a real classical clip with *no* genre change dropped P(classical) from 0.73 to 0.18–0.32, so "toward classical" could not succeed under that judge. A **second, blur-robust judge** (same network and data, with half of each batch smoothed) was added post hoc. It passed all five checks fixed in advance, the last narrowly. We report both judges.

### 5.4 ACE-Step Cover settings (inference-time experiment)

The session 23 notebook varies three settings of a latent diffusion model: the number of steps, the guidance and the seed. On ACE-Step turbo, two of them are fixed (8 steps, no guidance, §4.3). The setting that matters is the one behind image-to-image: how much noise the generation starts from.

On the team's RTX 3080 (10 GB) we ran ACE-Step 1.5 turbo (8 steps, no LoRA) through our server and measured chroma and CLAP on the demo sources.

**First finding: with the default settings, Cover ignored the source.** At every `audio_cover_strength` from 0.2 to 1.0, chroma similarity to the source was about 0.05, the level of an unrelated piece. Reading the turbo model's code showed why. `cover_noise_strength` defaults to 0, so the diffusion starts from pure noise, and the source only enters through coarse semantic hints. ACE-Step's own interface sets it to 0.2 for covers.

**Sweep.** Four directions, one seed, `cover_noise_strength` from 0.1 to 0.8 (all runs in Appendix A). Mean over the directions measured at each value:

| `cover_noise_strength` | Notes kept (chroma) | Sounds like target (CLAP) | Directions |
|---|--:|--:|--:|
| 0.1 | 0.07 | 0.42 | 2 |
| 0.2 | 0.28 | 0.40 | 4 |
| 0.3 | 0.37 | 0.25 | 3 |
| 0.4 | 0.61 | 0.21 | 4 |
| 0.5 | 0.78 | 0.20 | 4 |

- The parameter is the real strength control: chroma rises steadily from 0.07 to 0.78 as it rises from 0.1 to 0.5.
- **`audio_cover_strength` barely mattered** once the noise level was set: at `cover_noise_strength` 0.6, values 0.0, 0.2 and 0.4 gave the same scores.
- The turbo schedule snaps the value to its eight timesteps, so 0.5 and 0.6 give identical output, as do 0.7 and 0.8.
- **Style depends on the direction.** Classical → jazz keeps the notes *and* sounds like jazz (chroma 0.69, CLAP 0.72 at 0.4). Metal → classical barely moves toward classical at any value that keeps the notes, as the team's LoRA outputs also show (§8.3).

**Decision:** presets *Subtle / Balanced / Bold* = `cover_noise_strength` 0.4 / 0.3 / 0.2 (with `audio_cover_strength` 0.6 / 0.4 / 0.2). Checked through the server with random seeds on pop → metal, the presets gave notes kept 0.62 / 0.48 / 0.22 and sounds-like-metal 0.04 / 0.25 / 0.65: a monotonic strength scale.

### 5.5 ACE-Step LoRA training

Two things are fixed by ACE-Step's trainer (§4.3):
- the method: adapters on the DiT's attention projections, a frozen audio VAE and text encoder, and a flow-matching loss on the 8 turbo timesteps;
- the input: preprocessed latents (§3.2).

The team chose the data and the hyperparameters.

> **To complete (ACE-Step track):** the LoRA training runs: training clips and captions (§3.2), rank and alpha, target modules, learning rate, steps, batch size, GPU and training time, and any runs compared (e.g. rank 8 vs 16, or steps). Also give the settings used to render the gallery outputs (`audio_cover_strength`, `cover_noise_strength`, seed). The plan (`PLANNING_SUMMARY.md` §6b) proposed sweeping rank {8, 16, 32}, steps {500, 1000, 2000} and clips {20, 50}, comparing against prompt-only Cover at the same strength.

The comparison the plan asked for, LoRA versus prompt-only Cover at the same settings, can be run with the server as it is: set the adapter paths in `server/presets.yaml` and render the 12 gallery directions with and without them.

### 5.6 MusicGen settings

We do not train MusicGen, so its experiments are about inference settings, as in the course's decoding exercises (session 17).

| Setting | What we use | Why |
|---|---|---|
| Checkpoint | `musicgen-melody` (mono, ≈1.5 B) on our server; `musicgen-stereo-melody` on the public Space | Only the melody checkpoints condition on a recording |
| Length | 30 s (≈1,500 decoding steps); 15 s on the Space | The Space's time limit |
| Decoding | Sampling (`do_sample`) with the library's default top-k of 50; a new seed per take | The model's own generation settings sample (`do_sample: true`); the seed is fixed only for comparisons |
| Strength | Classifier-free guidance 2.0 / 3.0 / 4.5 for *Subtle* / *Balanced* / *Bold* | Centred on the model's default (3.0). Higher guidance follows the caption and melody more closely, at some cost in variety (the trade-off session 23 showed for images) |

**An experiment with a control found a library bug.** Before trusting the melody conditioning, we ran the model twice on the same clip and caption: once with the real melody and once with an empty one.
- **Before the fix:** with transformers 4.57, the two outputs were **bit-identical**. The first generation step dropped both the melody and the text conditioning, so the model was generating unconditioned music.
- **The fix:** a small patch (`keep_conditioning_on_first_step` in `server/backends/musicgen.py`) restores both.
- **After the fix:** chroma to the source was 0.52 with the real melody, against 0.01 with the empty one. That is in line with the team's gallery output for the same clip (0.53).

Without measuring notes kept, a silently unconditioned model would have looked like a working one.

**Not yet measured:** a guidance sweep against notes kept and genre reached, like the ACE-Step sweep in §5.4. The server can run it as it is.

---

## 6. Style embeddings

The brief asks for "a method to extract style embeddings from music samples". Each model keeps style in a different place:
- **The VAE** extracts a style embedding from audio (§6.1).
- **ACE-Step and MusicGen** take style from a text embedding of the genre caption. In ACE-Step, LoRA weights trained on audio also reshape what that caption means (§6.2, §6.3).
- **A fourth embedding, CLAP,** judges all three. It is deliberately kept apart from the models (§6.4).

### 6.1 VAE: the style code `z_s` (the embedding we transfer with)

- **What it is.** 32 numbers per ~3 s window, from the style encoder's time-pooled features (§4.2). A clip's style is the mean over its windows.
- **How genre enters it.** A linear genre classifier on `z_s` (loss weight γ) organises the space by genre during training. The checkpoint stores, per genre, the **centroid** of training styles and **8 example styles** from real training pieces, including the medoid ("most typical piece").
- **How we look at it.** `export_web.py` stores a 2-D principal-component projection of the example styles. The site's *Studio* draws it as a style map, showing the upload's style, where the transfer moves it, and the target genre's pieces.
- **What it is not.** The classifier is part of the VAE and was trained on synthesised audio. On the 8 real demo clips it names the right genre only **2 times out of 8**, so the site shows its bars as a look inside the model, not as a verdict.
- **Course link.** Pooling a sequence into one fixed-size vector is how the sentence-embedding models of sessions 25–26 turn a passage into one vector. Our style encoder does the same over time.

### 6.2 ACE-Step: a caption embedding, reshaped by the LoRA

- **The caption.** The target genre enters as text: a caption from `site/js/config.js` → `captions`, e.g. "jazz, swing feel, saxophone, upright bass, piano comping, brushed drums". Qwen3-Embedding encodes it into a sequence of vectors, which the DiT reads through attention at every denoising step.
- **The LoRA, a second embedding.** The adapters are a **weight-space** style embedding: the team's idea of each genre lives in small low-rank matrices, not in a vector. They change how the DiT responds to the same caption.
### 6.3 MusicGen: a caption embedding, with the melody as content

- **The split.** The caption is encoded by T5 and placed, together with the chroma, in front of the audio tokens (§4.4). The two channels split the job cleanly: **the T5 embedding of the caption carries the style**, and **the chromagram carries the content**.
- **No style from audio.** Unlike the VAE, MusicGen-Melody takes no style vector from audio: the genre is described, not measured.

### 6.4 CLAP embeddings (the independent judge)

To judge real recordings without circularity, we use LAION-CLAP (Wu et al., 2023; `laion/clap-htsat-unfused`). It is a contrastive audio–text model that none of our models was trained or tuned with.

- **Audio embedding:** the mean of the embeddings of exact 10 s chunks of the clip, so the processor never crops at random.
- **Genre embedding:** the mean text embedding over three templates ("{} music", "a recording of {} music", "this is a {} song"), with "heavy metal" for metal.
- **Score:** a softmax over cosine similarities gives P(genre). It names the right genre for **7 of the 8** real demo clips.
- **Course link.** This is the semantic-matching exercise of session 26, with audio in place of a question: embed both sides, normalise, and rank by cosine similarity. As the notebook warns, the scores measure similarity, not certainty, so we compare them against a floor and a ceiling (§8).

---

## 7. The transfer mechanism

| Preset | `strength` | VAE: style mix *s* | ACE-Step: `audio_cover_strength` / `cover_noise_strength` | MusicGen: guidance |
|---|---|---|---|---|
| Subtle | 0.4 | 0.4 | 0.6 / 0.4 | 2.0 |
| Balanced | 0.7 | 0.7 | 0.4 / 0.3 | 3.0 |
| Bold | 1.0 | 1.0 | 0.2 / 0.2 | 4.5 |

The site's presets live in one file, `site/js/config.js`, which the server also reads. `cover_noise_strength` is server-only, in `server/presets.yaml`.

- **VAE.** Encode the clip to `z_c` and `z_s`. Replace the style by `z_s' = (1 − s)·z_s + s·target`, where *target* is one real piece's style (or the centroid). Decode with the original `z_c`, then vocode. Long clips are processed in 256-frame windows with 32-frame overlaps and linear cross-fades. In the browser, the encoder result is cached, so changing the genre or strength reruns only the decoder and vocoder.
- **ACE-Step Cover** works like image-to-image (§4.3). The caption sets the target genre, and the LoRA, when loaded, reshapes what it means. The source enters twice:
  - as the starting point: its latents, noised according to `cover_noise_strength`;
  - as semantic hints, for the first `audio_cover_strength` fraction of the 8 steps.
- **MusicGen-Melody** works like the course's GPT with a prompt (§4.4):
  - the caption and the upload's one-hot chromagram are the prefix;
  - the transformer samples new EnCodec tokens one step at a time;
  - guidance sets how hard the conditioning is followed.
- **Orchestra GPT.** Read the song's melody, chords and band; place flute, strings and harp by rule; the GPT writes the rest of the orchestra 2 bars at a time, conditioned on the tune and chords, and the candidate (of 16) closest to the band is kept (§4.5). Its "strength" is the choice among candidates, not a knob.

---

## 8. Evaluation and findings

### 8.1 Metrics

| Metric | Measures | Reading it |
|---|---|---|
| **Chroma similarity** to the source (`vae.audio.chroma_similarity`) | Notes kept: the same pitch classes over time | 1 = same notes; unrelated pieces score about 0.04–0.07; changing instruments alone lowers it to about 0.7 |
| **Judge P(target)**: the VAE's probe on synthesised held-out pieces; CLAP on real recordings | Target genre reached | Compare against the unchanged input (floor) and the references (ceiling) |
| **Harmonic mean** of the two | Both at once | High only if both are high; the headline for decisions |

We also computed the distance to the references (`ref_error`) but do not tune on it: it rewards blur, since an average of the references scores better than any real one.

### 8.2 The VAE on held-out pieces (four genres, 12 directions)

Headline: the mean over the 12 directions of the harmonic mean of judge and chroma, with one real piece's style (VAE rows: means of two seeds).

| | Validation · first judge | Validation · blur-robust judge | **Test · first judge** | Test · blur-robust judge |
|---|--:|--:|--:|--:|
| Unchanged input | 0.180 | 0.182 | 0.143 | 0.161 |
| EQ matching | 0.237 | 0.221 | 0.209 | 0.194 |
| VAE, 6000 steps (`g4`) | 0.349 | 0.449 | 0.352 | 0.433 |
| **VAE, 18000 steps (`g4L`)** | 0.381 | 0.468 | **0.371** | 0.444 |
| References (same notes, real line-ups) | 0.493 | 0.495 | 0.471 | 0.478 |

- The VAE **closes most of the gap** between the unchanged input and the references, and clearly beats a no-learning timbre change (EQ).
- **Toward classical fails under the first judge** (test 0.03–0.09) because of decoder blur (§5.3). Under the blur-robust judge it reaches 0.43–0.50 (references 0.41–0.57).
- Toward metal from jazz and pop stays weak (0.24–0.32 vs 0.40 for the references, validation).

### 8.3 Supplementary: automatic scores of the gallery renders

> These are **automatic scores computed afterwards on the gallery files** (chroma and CLAP zero-shot), not results from the team's ACE-Step and MusicGen notebooks, which are the primary evaluation of those two models (to complete). They are kept here for the record and are **not** used on the site or in the presentation.

Means over the 12 directions; one 29 s clip per direction (`site/demo/metrics.json`).

| | Notes kept (chroma) | Sounds like target (CLAP) | Harmonic mean (mean per output) |
|---|--:|--:|--:|
| Unchanged source (floor) | 1.00 | 0.08 | 0.12 |
| VAE | 0.45 | 0.27 | 0.30 |
| ACE-Step 1.5 + LoRA (team settings) | 0.48 | 0.19 | 0.23 |
| **MusicGen-Melody** | 0.46 | **0.47** | **0.43** |
| Real clip of the target genre (ceiling for style) | 0.07 | 0.76 | 0.13 |

<details>
<summary>Per direction (chroma / CLAP)</summary>

| Direction | VAE | ACE-Step + LoRA | MusicGen | Reference CLAP |
|---|---|---|---|--:|
| classical → jazz | 0.60 / 0.24 | 0.62 / 0.69 | 0.53 / 0.68 | 0.96 |
| classical → metal | 0.69 / 0.39 | 0.61 / 0.00 | 0.55 / 0.51 | 1.00 |
| classical → pop | 0.66 / 0.49 | 0.59 / 0.10 | 0.52 / 0.52 | 0.47 |
| jazz → classical | 0.39 / 0.05 | 0.42 / 0.24 | 0.40 / 0.27 | 0.60 |
| jazz → metal | 0.36 / 0.58 | 0.43 / 0.05 | 0.37 / 0.32 | 1.00 |
| jazz → pop | 0.39 / 0.30 | 0.45 / 0.04 | 0.36 / 0.41 | 0.47 |
| metal → classical | 0.33 / 0.01 | 0.32 / 0.05 | 0.41 / 0.09 | 0.60 |
| metal → jazz | 0.25 / 0.06 | 0.25 / 0.04 | 0.43 / 0.75 | 0.96 |
| metal → pop | 0.29 / 0.22 | 0.31 / 0.01 | 0.42 / 0.27 | 0.47 |
| pop → classical | 0.48 / 0.07 | 0.58 / 0.48 | 0.52 / 0.08 | 0.60 |
| pop → jazz | 0.44 / 0.25 | 0.58 / 0.44 | 0.51 / 0.76 | 0.96 |
| pop → metal | 0.49 / 0.59 | 0.58 / 0.17 | 0.49 / 0.96 | 1.00 |

</details>

**What we conclude:**

- **MusicGen gives the best balance on real recordings.** It reaches the target genre most often while keeping as many notes as the others, because it re-composes a new performance around the melody rather than editing the sound.
- **The VAE keeps notes at a similar level and moves less.** Its sound is limited by Griffin-Lim and by training only on synthesised audio. It is the only model that runs on the visitor's device, in about 12 s for 30 s of audio.
- **ACE-Step + LoRA, at the team's settings, keeps slightly more notes but moves least.** §5.4 shows why, and how to move further: lower `cover_noise_strength` trades notes for genre along a clean curve.
- **Leaving metal is hard for every model** (CLAP ≤ 0.09 toward classical). Distortion and dense drums dominate the input.
- **Caveats.** One clip per direction; a zero-shot judge; no blind listening test yet. The CLAP judge's own ceiling for pop is low (references 0.47), so "pop" scores read lower for every model.

### 8.4 Runtime

| Model | Where | Time for 30 s of audio |
|---|---|---|
| VAE | Visitor's browser (ONNX Runtime Web, Griffin-Lim 64 iterations) | ≈ 12 s on a desktop PC |
| VAE | Python, CPU | 3.6 s |
| VAE | GPU server, RTX 3080 | 1–3 s |
| ACE-Step 1.5 turbo | GPU server, RTX 3080 (10 GB, models offloaded between jobs) | 8–16 s |
| MusicGen-Melody (fp16) | GPU server, RTX 3080 | ≈ 52 s |

---

## 9. The system and codebase

### 9.1 Architecture

Full write-up: [`team-document/05_WEB_ARCHITECTURE.md`](team-document/05_WEB_ARCHITECTURE.md); deployment: [`team-document/06_DEPLOYMENT_STRATEGY.md`](team-document/06_DEPLOYMENT_STRATEGY.md).

```
GitHub Pages (static site/)                                   The Mindscape app and team tools
┌──────────────────────────────────────────────────────┐      ┌──────────────────────────────────────┐
│ Upload or demo clip → decode in the browser            │      │ server/: FastAPI GPU server, the     │
│  ├─ VAE (live): ONNX encoder/decoder + mel +            │      │   app: localhost:8000 (all 4 models) │
│  │   Griffin-Lim in a Web Worker → any clip             │      │ team notebooks: ACE-Step + LoRA,     │
│  ├─ ACE-Step + LoRA, MusicGen: the team's renders       │      │   MusicGen renders                   │
│  │   (4 demo clips × 3 targets), played from the wheel  │      │ orchestra/: Python package + notebook│
│  ├─ Orchestra GPT: 3 demo clips → classical             │      │ scripts/build_orchestra_demo.py      │
│  └─ Compare: 4 sources × 3 targets × 4 models + refs    │      └──────────────────────────────────────┘
└──────────────────────────────────────────────────────┘
```

- **The VAE runs in the browser.** `vae/export_web.py` exports the encoder and decoder to ONNX (opset 17) with the normalisation, filterbank, centroids and PCA. The mel transform, windowing, NNLS mel inversion and Griffin-Lim are ported to JavaScript (`site/js/vae/dsp.js`) and checked against PyTorch: mel error 7e-4 and transfer error 4e-5 on a 29 s clip; ONNX vs PyTorch < 1e-4.
- **The large models are shown through the team's renders.** They need a GPU, the free Hugging Face Spaces have small quotas and no LoRA, and a GPU server costs money to keep online. Choosing ACE-Step or MusicGen in the Studio turns the wheel into a player for their examples, next to a real clip of each genre.
- **One source of truth.** Genres, presets, methods and captions live in `site/js/config.js`, which the server also reads. `docs/engineering/CONSTITUTION.md` holds the contracts and the honesty rules for the site.

### 9.2 Repository map

| Folder | Contents |
|---|---|
| `model/vae/` | Data preparation, the VAE, training, evaluation, judges, transfer and ONNX export (§3–§8) |
| `model/tests/` | 91 unit tests (data, audio, networks, training, transfer, vocoder) |
| `orchestra/` | The orchestra GPT: data, training, evaluation, song → orchestra, tests and the notebook (§4.5) |
| `server/` | The model server, the Mindscape app's engine: FastAPI, backends (`vae`, `musicgen`, `acestep`, `orchestra`, `mock`), presets, Colab notebook |
| `app/`, `Mindscape - *.bat` | The Mindscape app on Windows: install once, start; it serves the site at http://localhost:8000/ with every model on the visitor's GPU |
| `scripts/` | `build_demo.py` (gallery and metrics), `check_site.py` (consistency checks), `parity/` (JS vs PyTorch) |
| `site/` | The static website: `index.html`, `css/`, `js/` (app, VAE worker, wheel, player) |
| `docs/` | This report, the project overview, `team-document/` (sections for the team's written document), `literature/`, `planning/` (history) and `engineering/` (the constitution and the AI-assistant guide); map in `docs/README.md` |

### 9.3 Quality and reproducibility

- **Tests:** 91 unit tests in `model/` (6 skipped without optional tools), JavaScript-vs-PyTorch parity checks, and `scripts/check_site.py`.
- **Continuous integration:** `site-check.yml` runs on every pull request (syntax, JSON, manifest paths, config sync). The site deploys only when a pull request into `prod` is merged.
- **Browser tests:** a headless-Chrome script checked the Studio (demo clip, upload, VAE, the ACE-Step, MusicGen and Orchestra GPT examples, the reference clip), every page and the phone layout, with 0 console errors.
- **Determinism:** data preparation is seeded; runs are named and their decision rules written before scoring.

---

## 10. Ethical considerations

| Risk | Where it arises | What we did | What remains |
|---|---|---|---|
| **Copyright in training data** | The pop, metal and jazz MIDI files are arrangements of copyrighted songs; GTZAN contains commercial recordings | MIDI used for training only, never published, not even as renders. 8 GTZAN excerpts published for non-commercial teaching and research, with credit and takedown on request. A licence log (§3.5) | A model trained on copyrighted material is itself a legal grey zone; the project stays non-commercial |
| **Imitation and consent** | Style transfer can imitate a specific artist | Targets are broad genres, not artists; no voice models; captions are genre descriptions; the orchestra GPT learnt from public-domain composers | A deployed product with free-text prompts would need a filter and an opt-out list |
| **Misattribution and misinformation** | A "cover" can be passed off as an original performance | Downloads are named with the method and genre (`…_mindscape-<method>-<genre>.wav`); the site and repository document how every output was made | No audio watermark yet (e.g. AudioSeal); listed as future work |
| **Privacy** | Users upload their own audio | The VAE runs on the device and nothing is uploaded; the site's ACE-Step, MusicGen and Orchestra GPT takes are pre-rendered files. The Mindscape app runs the GPU models on the visitor's own computer: it listens on 127.0.0.1 only, the Studio says where a clip goes before Transform, and temporary files are deleted after each job | A live server deployment would need a clear notice and deletion after each job |
| **Bias and representation** | Four Western genres; synthetic training audio; Western classical scores for the orchestra GPT; a Western-centric CLAP judge | Stated wherever results appear; judges validated on real clips (CLAP 7/8; VAE classifier 2/8, shown as such) | Results say little about other musical traditions. Genre labels are stereotypes ("metal = distortion") that the models reinforce |
| **Licences of the models** | MusicGen weights are CC BY-NC 4.0; BigVGAN was trained partly on MusicNet recordings | Licences shown on the site; MusicGen kept to non-commercial use; BigVGAN's training data disclosed | Any commercial use would need different weights |
| **Honest evaluation** | Many runs and small validation sets invite over-claiming | Rules fixed before scoring; test split scored once; post hoc findings labelled; failures reported (toward classical, out of metal) | No blind listening test yet |
| **Environmental cost** | GPU training and inference | A small model trained from scratch (minutes per run); large models reused rather than retrained; LoRA instead of full fine-tuning | Free GPU Spaces hide their energy cost from users |

---

## 11. Limitations and future work

**Limitations**

1. **The VAE learnt from synthesised audio only**, so it sounds best on MIDI-like input and transfers less on real recordings.
1. **The orchestra GPT needs one clear singer** (15–20% of sung notes missed), knows only major and minor chords on a 4/4 grid, and remembers about 2 bars; its songs were judged by ear, mostly by one listener.
2. **Decoder blur and the Griffin-Lim vocoder** limit the VAE's sound quality, and blur hides classical timbre from the first judge.
3. **One clip per direction** in the cross-model comparison, and a zero-shot judge: the comparison is illustrative, not significant.
4. **The team's LoRA gallery settings were not stored**, so its outputs cannot be reproduced exactly, and the LoRA vs prompt-only comparison is still open.
5. **No blind listening test** with human raters.

**Next steps, in order of expected value**

1. A **blind listening test** (e.g. 10 listeners rating genre match and melody similarity) on the 12 gallery directions.
2. **LoRA vs prompt-only Cover** at identical settings across the `cover_noise_strength` sweep, with several seeds.
3. A **sharper VAE decoder** (adversarial or feature-matching loss) and **real-recording fine-tuning** (MusicNet audio for classical).
4. **More clips per direction** (e.g. 10) for confidence intervals on the cross-model results.
5. An **audio watermark** on generated outputs.

---

## 12. Conclusion

We built genre transfer four ways and measured the two we trained from scratch against a floor and a ceiling (full text: [`team-document/09_CONCLUSION.md`](team-document/09_CONCLUSION.md)):
- a **variational autoencoder** we designed and trained, which separates content from style in sound and runs in a browser (test 0.371 vs 0.143 unchanged and 0.471 references);
- an **orchestra GPT** we designed and trained, which writes an orchestra around a tune with no paired data, by self-supervision on classical scores (95% of the tune kept; chord fit 0.747 vs 0.749 for real composers);
- a **latent diffusion model** the team fine-tuned with LoRA, and an **autoregressive transformer** conditioned on the melody: the most realistic sound, at the cost of a GPU.

- **Designing models ourselves taught us what "style" can mean inside a network.** Forcing timbre out of the VAE's content code gives a controllable style space; giving the GPT the tune and chords leaves it only the orchestra to learn.
- **Training order and checks matter.** Paired examples made the VAE change instruments instead of copying them; teaching the tune before the memory stopped the GPT copying itself, which only a wrong-tune test revealed.
- **Genre transfer is a trade-off** between sounding like the new genre and staying the same piece. It has to be measured on both axes, against a floor (do nothing, or a simple rule) and a ceiling (real music), and listened to.

---

## 13. Team and contributions

> **To complete (team):** names and roles. The plan's roles were: Data Engineer (data, licences, preprocessing), Data Scientists (diffusion track, VAE track, style embeddings and evaluation), Software Engineers (website, server), Data Visualizer (figures, slides) and DevOps (GPU environments).

| Member | Role | Main contributions |
|---|---|---|
| David | Website | The static site, the VAE in the browser, the example player, the Mindscape app (GPU server and launchers), deployment |
| William | Orchestra GPT | Data, model selection, training, evaluation and song pipeline of the orchestra GPT (§4.5) |
| *(to complete)* | | |

---

## 14. References

Full list: [`LITERATURE_REVIEW.md` → References](literature/LITERATURE_REVIEW.md#references).

- Bittner, R. M., et al. (2022). A lightweight instrument-agnostic model for polyphonic note transcription and multipitch estimation (Basic Pitch). *ICASSP 2022*. arXiv:2203.09893.
- Caillon, A., & Esling, P. (2021). RAVE: A variational autoencoder for fast and high-quality neural audio synthesis. arXiv:2111.05011.
- Copet, J., et al. (2023). Simple and controllable music generation (MusicGen). *NeurIPS 2023*. arXiv:2306.05284.
- Défossez, A., Copet, J., Synnaeve, G., & Adi, Y. (2022). High fidelity neural audio compression (EnCodec). arXiv:2210.13438.
- Gong, J., Song, Y., Zhao, W., Wang, S., Xu, S., Guo, J., & Yang, X. (2026). ACE-Step 1.5: Pushing the boundaries of open-source music generation. arXiv:2602.00744.
- Griffin, D., & Lim, J. (1984). Signal estimation from modified short-time Fourier transform. *IEEE Transactions on Acoustics, Speech, and Signal Processing*, 32(2), 236–243.
- Ho, J., & Salimans, T. (2022). Classifier-free diffusion guidance. arXiv:2207.12598.
- Hu, E. J., et al. (2022). LoRA: Low-rank adaptation of large language models. *ICLR 2022*. arXiv:2106.09685.
- Kingma, D. P., & Welling, M. (2014). Auto-encoding variational Bayes. *ICLR 2014*. arXiv:1312.6114.
- Lipman, Y., et al. (2023). Flow matching for generative modeling. *ICLR 2023*. arXiv:2210.02747.
- Lee, S., Ping, W., Ginsburg, B., et al. (2023). BigVGAN: A universal neural vocoder with large-scale training. *ICLR 2023*. arXiv:2206.04658.
- Meng, C., et al. (2022). SDEdit: Guided image synthesis and editing with stochastic differential equations. *ICLR 2022*. arXiv:2108.01073.
- Mor, N., Wolf, L., Polyak, A., & Taigman, Y. (2019). A universal music translation network. *ICLR 2019*. arXiv:1805.07848.
- Peebles, W., & Xie, S. (2023). Scalable diffusion models with transformers. *ICCV 2023*. arXiv:2212.09748.
- Perez, E., Strub, F., de Vries, H., Dumoulin, V., & Courville, A. (2018). FiLM: Visual reasoning with a general conditioning layer. *AAAI 2018*. arXiv:1709.07871.
- Raffel, C. (2016). *Learning-based methods for comparing sequences, with applications to audio-to-MIDI alignment and matching* (Lakh MIDI dataset). PhD thesis, Columbia University.
- Rombach, R., et al. (2022). High-resolution image synthesis with latent diffusion models. *CVPR 2022*. arXiv:2112.10752.
- Schreiber, H. (2015). Improving genre annotations for the Million Song Dataset. *ISMIR 2015*.
- Thickstun, J., Harchaoui, Z., & Kakade, S. (2017). Learning features of music from scratch (MusicNet). *ICLR 2017*. arXiv:1611.09827.
- Tzanetakis, G., & Cook, P. (2002). Musical genre classification of audio signals. *IEEE Transactions on Speech and Audio Processing*, 10(5).
- Ulyanov, D., Vedaldi, A., & Lempitsky, V. (2016). Instance normalization: The missing ingredient for fast stylization. arXiv:1607.08022.
- Wu, Y., et al. (2023). Large-scale contrastive language-audio pretraining with feature fusion and keyword-to-caption augmentation (LAION-CLAP). *ICASSP 2023*. arXiv:2211.06687.

**Course materials.** Advanced AI course notebooks, IE University, 2026: session 4 (pretrained models and transfer learning), sessions 10–11 (autoencoders and variational autoencoders), session 15 (LSTM text generation), sessions 17 and 21 (building a GPT-style transformer), session 23 (latent diffusion with Stable Diffusion 1.5) and sessions 25–26 (embeddings and semantic retrieval).

**Model documentation.** ACE-Step 1.5 repository (github.com/ace-step/ACE-Step-1.5): configuration files, `acestep/training/` and `docs/en/LoRA_Training_Tutorial.md`, read 2026-12-12. MusicGen-Melody model card and configuration (huggingface.co/facebook/musicgen-melody) and its `transformers` implementation (4.57).

---

## Appendix A: ACE-Step Cover sweep, all runs

RTX 3080, ACE-Step 1.5 turbo (8 steps, shift 3), **no LoRA**, captions from `config.js`, 30 s, seed 7. Chroma is to the source; CLAP is P(target genre). The source clips are the demo excerpts (§3.4).

| Direction | `audio_cover_strength` | `cover_noise_strength` | Chroma | CLAP P(target) |
|---|--:|--:|--:|--:|
| classical → jazz | 0.4 | 0.0 | 0.05 | 0.96 |
| classical → jazz | 1.0 | 0.0 | 0.10 | 0.97 |
| classical → jazz | 0.4 | 0.2 | 0.39 | 0.91 |
| classical → jazz | 0.2 | 0.3 | 0.50 | 0.57 |
| classical → jazz | 0.4 | 0.4 | 0.69 | 0.72 |
| classical → jazz | 0.2 | 0.4 | 0.67 | 0.71 |
| classical → jazz | 0.4 | 0.5 | 0.84 | 0.75 |
| classical → jazz | 0.0 / 0.2 / 0.4 | 0.6 | 0.84 | 0.75–0.76 |
| classical → jazz | 0.6 | 0.7 | 0.94 | 0.70 |
| classical → jazz | 0.4 | 0.8 | 0.94 | 0.71 |
| pop → metal | 0.2 | 0.1 | 0.06 | 0.63 |
| pop → metal | 0.2 | 0.2 | 0.28 | 0.16 |
| pop → metal | 0.2 | 0.3 | 0.42 | 0.14 |
| pop → metal | 0.4 | 0.4 | 0.62 | 0.05 |
| pop → metal | 0.4 | 0.5 | 0.80 | 0.03 |
| pop → metal | 0.6 | 0.7 | 0.93 | 0.03 |
| metal → classical | 0.2 | 0.1 | 0.09 | 0.22 |
| metal → classical | 0.2 | 0.2 | 0.18 | 0.05 |
| metal → classical | 0.2 | 0.3 | 0.18 | 0.04 |
| metal → classical | 0.4 | 0.4 | 0.49 | 0.00 |
| metal → classical | 0.4 | 0.5 | 0.70 | 0.00 |
| metal → classical | 0.6 | 0.7 | 0.87 | 0.00 |
| jazz → pop | 0.2 | 0.2 | 0.27 | 0.46 |
| jazz → pop | 0.4 | 0.4 | 0.63 | 0.05 |
| jazz → pop | 0.6 | 0.5 | 0.79 | 0.02 |

Through the server with random seeds (pop → metal, presets): Subtle 0.62 / 0.04, Balanced 0.48 / 0.25, Bold 0.22 / 0.65.

---

## Appendix B: Reproducing the results

```bash
# VAE: data, judge, training, evaluation (model/README.md has every flag)
cd model
python -m unittest
python -m vae.prepare                       # ~20 min, ~1.6 GB of downloads
python -m vae.probe                         # first judge;  --robust for the second
python -m vae.train --name g4L_s0 --pair 0.5 --steps 18000
python -m vae.evaluate --name g4L_s0
python -m vae.export_web --checkpoint runs/demo/best.pt --out ../site/models/vae

# Gallery and cross-model metrics (needs the team's output folders and ffmpeg)
python scripts/build_demo.py --ace-step <folder> --musicgen <folder>

# The site, locally
cd site && python -m http.server 8000

# All four models on a local NVIDIA GPU: the Mindscape app (Windows; see app/README.md)
powershell -ExecutionPolicy Bypass -File app\install.ps1    # once
powershell -ExecutionPolicy Bypass -File app\start.ps1      # then open http://localhost:8000/
```
