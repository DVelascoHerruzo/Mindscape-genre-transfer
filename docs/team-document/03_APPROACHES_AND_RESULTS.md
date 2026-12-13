# Approaches and results

We built genre transfer four ways, one for each family of generative model in the course. This section covers each approach in turn: what it is, its data, what we trained or tuned, and its results. The Orchestra GPT has its own section (04).

| | VAE | ACE-Step 1.5 + LoRA | MusicGen-Melody | Orchestra GPT |
|---|---|---|---|---|
| **Family (course sessions)** | Variational autoencoder (10–11) | Latent diffusion + fine-tuning (4, 23) | Autoregressive transformer (17, 21) | Autoregressive transformer (17, 21) |
| **What we did** | Designed and trained from scratch | Fine-tuned with LoRA | Used as released; chose the conditioning | Designed and trained from scratch |
| **Size** | 8.05 M parameters | ≈2 B (denoiser) | ≈1.5 B | 3.47 M parameters |
| **Works on** | Log-mel spectrograms | Audio latents | EnCodec audio tokens | Notes |
| **Keeps the piece through** | The content code `z_c` | Starting from a noised copy | The song's chromagram | The tune and chords, given |
| **The style lives in** | The style code `z_s` | Caption + LoRA weights | Caption | Weights learnt from 986 scores |
| **Strength control** | Style mix *s* | Cover strength | Classifier-free guidance | Choice among 16 candidates |

---

## A. VAE (designed and trained by us)

**Idea.** Split a spectrogram into *what is played* (content) and *how it sounds* (style), then swap the style.

```
               ┌─► content encoder ─► z_c (32 numbers every ~46 ms) ─┐
audio ─► mel ──┤                                                     ├─► decoder ─► mel ─► Griffin-Lim ─► audio
               └─► style encoder ───► z_s (32 numbers per window) ───┘
transfer:  z_s' = (1 − s)·z_s + s·target      (target = a real piece of the target genre)
```

- **The content encoder cannot carry tone colour.** It removes each band's average and normalises each channel, which erases the spectral fingerprint of the instruments.
- **The style encoder cannot carry timing.** It averages over the whole window.
- **The decoder gets the sound back only from the style**, through FiLM layers.
- **A genre classifier on `z_s`** organises the style space by genre: this is our **style embedding**.

**Data.** 569 MIDI pieces, rendered to audio with one soundfont:
- classical: MusicNet;
- pop: the Kaggle music_midi_dataset;
- metal: metal-midi.grahamdowney.com;
- jazz: Lakh MIDI.

The data is split by piece, so validation and test are unseen music, and augmented by transposition.

**Experiments** (validation split; source `model/README.md`):

| Experiment | Result | Decision |
|---|---|---|
| KL weight β = 0.01 / 0.05 / 0.10 | Combined score 0.361 / 0.394 / 0.411 | β = 0.10 |
| Plain autoencoder vs VAE | The VAE reaches pop better (0.84 vs 0.79); both fail toward classical | Keep the VAE |
| Why pop → classical failed | Removing drums alone: 0.13; changing instruments alone: 0.17; both: **0.84** | Train on **pairs**: the same notes on another genre's instruments |
| Paired training | Pop → classical rose from 0.07 to **0.62** (references 0.84) | The decisive change |
| Target style: genre average vs one real piece | One real piece: +0.35 toward classical | Use one real piece |
| 6,000 vs 18,000 steps | Test +0.019 | 18,000 steps for the demo |

**Results on held-out pieces** (mean over 12 directions of the harmonic mean of "sounds like the target" and "notes kept"):

| | Test score |
|---|--:|
| Unchanged input (floor) | 0.143 |
| EQ matching (no learning) | 0.209 |
| **VAE** | **0.371** |
| References: same notes on real line-ups (ceiling) | 0.471 |

The VAE closes most of the gap between doing nothing and the references. It is weakest toward classical, where the decoder's blur hides the timbre, and on real recordings, because it learnt from synthesised audio. It is small enough to run in a web browser: about 12 s for a 30 s clip.

---

## B. ACE-Step 1.5 + LoRA (fine-tuned by the team)

**Idea.** A latent diffusion model, like the Stable Diffusion pipeline of session 23, applied to music:
- an audio autoencoder turns 48 kHz audio into latents (64 numbers, 25 per second);
- a text encoder reads the genre caption;
- a 2-billion-parameter diffusion transformer removes noise step by step.

Its **Cover** task is the audio version of image-to-image: it starts from a noised copy of the song and re-renders it from a caption such as "jazz, swing feel, saxophone…".

**What the team trained: LoRA adapters.** Every original weight stays frozen. Small low-rank matrices (`ΔW = B·A`) are learnt beside the attention layers, on genre clips from GTZAN. They shift what a caption such as "jazz" means toward the team's examples of jazz. This is the team's **style embedding** for this model: it lives in weights, not in a vector.

> **To complete (ACE-Step owner), from the notebook:**
> - the training clips and captions;
> - rank, learning rate, steps and training time;
> - the settings used for the 12 examples on the site;
> - the results.

**On the website:** 12 examples (4 demo clips × 3 target genres).

---

## C. MusicGen-Melody (used as released)

**Idea.** A GPT for audio, like the course's mini-GPT (sessions 17 and 21):
- a tokenizer (EnCodec) turns audio into 4 streams of tokens, 50 per second;
- a 1.5-billion-parameter transformer predicts the next tokens.

It is conditioned on two things:
- the **genre caption**, which carries the style;
- the song's **chromagram**, the strongest pitch class in each frame, which carries the melody.

So it does not edit the recording: it **composes a new performance** around the melody, in the genre the caption describes. Classifier-free guidance sets how closely it follows both.

**What we did.** We chose the conditioning and the guidance, and found a library bug with a control experiment. With transformers 4.57, the first generation step dropped both the melody and the caption: a run with the real melody and a run with an empty one gave bit-identical audio. After a small fix, the output kept the song's notes (chroma 0.52, against 0.01 with the empty melody).

> **To complete (MusicGen owner), from the notebook:**
> - the settings used for the 12 examples on the site;
> - the results.

**On the website:** 12 examples (4 demo clips × 3 target genres).

---

## D. Orchestra GPT (designed and trained by us)

A song with a melody becomes a classical orchestra arrangement. A GPT-2 that we trained from scratch on 986 orchestral pieces keeps **95%** of the tune on unseen music. It matches real composers on chord fit (0.747 vs 0.749), silence and instrument balance.

Full section: [`04_ORCHESTRA_GPT.md`](04_ORCHESTRA_GPT.md).

**On the website:** 3 examples (the jazz, metal and pop demo clips → classical).

---

## What the comparison shows

- **Each approach keeps the piece in a different place**: a content code, a noised copy, a chromagram, or the tune and chords given as notes. That choice decides what survives the transfer.
- **The models we built** explain *why* a transfer works and run anywhere: the VAE runs in a browser.
- **The large pretrained models** give the most realistic sound, at the cost of a GPU and less control.
- **Every approach trades "sounds like the target" against "stays the same piece".** The examples on the site have one clip per direction, so they illustrate the models; they do not rank them.
