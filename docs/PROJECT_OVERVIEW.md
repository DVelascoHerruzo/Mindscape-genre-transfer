# Mindscape: the whole project on one page

**Advanced AI · Group Project II, *Exploring Style Transfer in Music Generation* · IE University · December 2026**

Live site: <https://dvelascoherruzo.github.io/Mindscape-genre-transfer/> · Code: <https://github.com/DVelascoHerruzo/Mindscape-genre-transfer>

This page explains the whole project in about ten minutes of reading. For the details, follow the links: the full report is [`REPORT.md`](REPORT.md), and the sections for the team's written document are in [`team-document/`](team-document/).

---

## 1. In one paragraph

Mindscape changes the **genre** of a piece of music (classical, jazz, metal or pop) while keeping its **melody and structure**. We built it **four ways**, one for each family of generative model in the course:
- a **VAE** we designed and trained from scratch;
- **ACE-Step 1.5**, a latent diffusion model the team fine-tuned with **LoRA**;
- **MusicGen-Melody**, a pretrained transformer conditioned on the melody;
- an **Orchestra GPT** we designed and trained from scratch.

A static **website** brings them together. The VAE runs live in the visitor's browser, and the other three play the examples the team rendered on the same demo clips.

## 2. The brief, and where each part is answered

The brief (Project II) asks for a system that "transfers the style of one piece of music onto another while maintaining structural and melodic coherence". It has a four-step roadmap and three deliverables.

| Brief | What we did | Where |
|---|---|---|
| **1. Literature review**: techniques, architectures, papers, tools | A short review of 84 sources (157 in the extended version), organised by technique family | [`literature/`](literature/) · report §2 |
| **2. Data collection and preprocessing**: MIDI or audio, several styles | MIDI for the VAE (the brief's suggested sources plus Lakh jazz), GTZAN audio for the LoRA, classical MIDI for the Orchestra GPT | report §3 |
| **3. Architectures**: explore, choose or design, train, tune hyperparameters | Four approaches; two designed and trained by us, one fine-tuned, one used as released; experiments on each | report §4–§5 |
| **4. Style embeddings and transfer**: extract style, apply it to other pieces | The VAE's style code `z_s`; caption embeddings and LoRA weights; the tune and chords as content for the GPT | report §6–§7 |
| **Deliverable 1: written document** | The team's document (sections in [`team-document/`](team-document/)) and the full report | [`REPORT.md`](REPORT.md) |
| **Deliverable 2: code** | This repository | [§9 below](#9-where-everything-is) |
| **Deliverable 3: presentation** | The team's deck (Canva), with speaker notes | the team's Canva |

## 3. What "changing the genre" means

A genre is three things at once:
- **timbre**: the instruments and the sound;
- **composition**: harmony, rhythm patterns and form;
- **performance**: articulation, swing and dynamics.

What must survive is what makes the piece recognisable: its **melody, harmony over time and structure**. The two goals pull against each other: the harder you push toward the new genre, the less of the original survives. So every approach has a **strength control**, and we measure both sides, against a floor (do nothing) and a ceiling (real music).

## 4. The four approaches

| | VAE | ACE-Step 1.5 + LoRA | MusicGen-Melody | Orchestra GPT |
|---|---|---|---|---|
| **Family (course sessions)** | Variational autoencoder (10–11) | Latent diffusion + fine-tuning (4, 23) | Autoregressive transformer (17, 21) | Autoregressive transformer (17, 21) |
| **What we did** | Designed and trained from scratch | Fine-tuned with LoRA | Used as released; chose the conditioning | Designed and trained from scratch |
| **Size** | 8.05 M parameters | ≈2 B (denoiser) | ≈1.5 B | 3.47 M parameters |
| **Works on** | Log-mel spectrograms | Audio latents | EnCodec audio tokens | Notes (MIDI tokens) |
| **Keeps the piece through** | The content code `z_c` | Starting from a noised copy of the song | The song's chromagram (melody) | The tune and chords, given as input |
| **The style lives in** | The style code `z_s` | The caption + LoRA weights | The caption | Weights learnt from 986 orchestral scores |
| **Genres** | All 12 directions | All 12 directions | All 12 directions | Any song with a melody → classical orchestra |
| **On the website** | Live in the browser, on any clip | 12 team examples | 12 team examples | 3 team examples |

How each one transfers style:
- **VAE.** Two encoders split a spectrogram into *what is played* (`z_c`) and *how it sounds* (`z_s`). Transfer replaces the style: `z_s' = (1 − s)·z_s + s·target`, where *target* is a real piece of the target genre. The decoder and a Griffin-Lim vocoder turn it back into sound.
- **ACE-Step + LoRA.** The *Cover* task: it starts the diffusion from a noised copy of the song and re-renders it from a genre caption. The team's LoRA adapters reshape what that caption means.
- **MusicGen-Melody.** A GPT over audio tokens. It reads the genre caption and the song's melody (chromagram), and composes a new performance around that melody.
- **Orchestra GPT.** It reads a song's singer, chords and band with pretrained tools (Demucs, Basic Pitch, librosa). A flute plays the melody, strings hold the chords, and a small GPT trained on classical scores writes the rest of the orchestra.

## 5. How everything connects

```
DATA                                   MODEL                                 OUTPUT                          WHERE YOU SEE IT
MusicNet · Kaggle pop · metal-midi ──► VAE (ours, trained) ──► ONNX export ──────────────────────► Studio: live on any clip
· Lakh jazz MIDI, rendered to audio                                                                (runs in the browser)
GTZAN clips ─────────────────────────► ACE-Step 1.5 + LoRA (fine-tuned) ──► 12 example renders ─┐
(pretrained by Meta) ────────────────► MusicGen-Melody (as released) ─────► 12 example renders ─┼─► Studio wheel + Compare
drengskapur classical MIDI ──────────► Orchestra GPT (ours, trained) ─────► 3 renders → classical┘   (site/demo/)
     (986 orchestral pieces)

4 GTZAN demo clips ──────── the same input to all four models, next to 4 real reference clips
Evaluation ─────────────── model/README.md (VAE) · orchestra/work/test.json (GPT) · the team's notebooks (ACE-Step, MusicGen)
                           └──► REPORT.md · the team's written document · the presentation · the site's Results page
```

- **One set of names.** The genres, strength presets and models are defined once, in `site/js/config.js`. The site, the checks and the model server all read that file.
- **One gallery.** `site/demo/manifest.json` lists every example: 4 demo clips, each sent to the other genres by each model, plus a real clip per genre. `scripts/build_demo.py` (VAE, ACE-Step, MusicGen) and `scripts/build_orchestra_demo.py` (Orchestra GPT) build it.
- **One source for the numbers.** The site, the report and the deck quote only the team's own results.

## 6. Data

| Approach | Data | Size and split |
|---|---|---|
| VAE | MIDI from MusicNet (classical), the Kaggle music_midi_dataset (pop), metal-midi.grahamdowney.com (metal) and Lakh (jazz), rendered to audio with one soundfont | 569 pieces, split by piece; augmented by transposition to 174–215 minutes per genre |
| ACE-Step + LoRA | GTZAN genre collection, 30 s clips | Pretrained by its authors; the team's LoRA training clips: *to complete* |
| MusicGen-Melody | None of ours: pretrained by Meta on ≈20,000 h of licensed music | — |
| Orchestra GPT | drengskapur/midi-classical-music (MIT): the orchestral pieces of 4,796 MIDI files | 986 pieces, 888 / 49 / 49 by piece; 61,158 / 2,751 / 3,728 two-bar examples |
| Gallery (all four) | 4 GTZAN excerpts of 29 s (one per genre) + 4 real reference clips | 12 directions per model |

## 7. Results (the team's own numbers)

**VAE, on held-out pieces** (mean over 12 directions of the harmonic mean of "sounds like the target" and "notes kept"; source: `model/README.md`):

| | Test score |
|---|--:|
| Unchanged input (floor) | 0.143 |
| EQ matching (no learning) | 0.209 |
| **VAE, 18,000 steps** | **0.371** |
| References: same notes on real line-ups (ceiling) | 0.471 |

The VAE closes most of the gap between doing nothing and the references. Its weak points are toward classical (decoder blur) and real recordings (it learnt from synthesised audio).

**Orchestra GPT, on unseen classical music** (50 test excerpts; source: `orchestra/work/test.json`):

| | Real composer | Simple rule | Our GPT |
|---|--:|--:|--:|
| Tune kept | 1.000 | 1.000 | 0.949 |
| Notes that fit the chord | 0.749 | 0.881 | 0.747 |
| Silence | 0.122 | 0.010 | 0.134 |
| Share of strings / brass / winds | 0.71 / 0.05 / 0.24 | 0.68 / 0.00 / 0.33 | 0.72 / 0.04 / 0.24 |

It keeps 95% of the tune and writes like the real composers, where the rule is too tidy.

**ACE-Step + LoRA and MusicGen:** evaluated in the team's notebooks (*to complete*). Their examples are on the site.

## 8. The website and its deployment

- **A static site on GitHub Pages**: no server, no cost, always online. It is published when a pull request into the `prod` branch is merged, after automatic checks.
- **The VAE runs in the browser.** It is exported to ONNX and runs in a Web Worker with ONNX Runtime Web. Its signal processing (mel spectrogram, Griffin-Lim) is ported to JavaScript and checked against PyTorch. A 30 s clip takes about 12 s, and **nothing is uploaded**.
- **The other three play the team's examples.** They need a GPU, which a static site does not have. Choosing one turns the wheel into a player: each genre plays that model's example on the demo clip, next to a real clip of the genre.
- **The Mindscape app runs all four for real.** On Windows with an NVIDIA GPU, `Mindscape - Install.bat` (once) and `Mindscape - Start.bat` start the model server, which also serves the site at `localhost:8000`. Every model then runs on the visitor's own GPU, on any clip. The VAE runs from its checkpoint, `best.pt`, which the site now publishes. The site can also be installed as an app that runs the VAE offline. See [`app/README.md`](../app/README.md).
- **Pages:** Studio (try it), Compare (every example side by side), Models (how each works), Results (the numbers above), About (brief, ethics, credits).

Details: [`team-document/05_WEB_ARCHITECTURE.md`](team-document/05_WEB_ARCHITECTURE.md) and [`team-document/06_DEPLOYMENT_STRATEGY.md`](team-document/06_DEPLOYMENT_STRATEGY.md).

## 9. Where everything is

| What | Where |
|---|---|
| The VAE: data, training, evaluation, export | [`model/`](../model/) · results in [`model/README.md`](../model/README.md) |
| The Orchestra GPT: data, training, evaluation, song → orchestra | [`orchestra/`](../orchestra/) · notebook [`music_to_orchestra.ipynb`](../orchestra/music_to_orchestra.ipynb) |
| ACE-Step + LoRA and MusicGen | the team's notebooks (*links to complete*); their renders in `site/demo/audio/` |
| The website | [`site/`](../site/) · [`site/README.md`](../site/README.md) |
| Build and check scripts | [`scripts/`](../scripts/) |
| The Mindscape app: installer, launcher, and the model server it runs | [`app/`](../app/), [`server/`](../server/) |
| Documents | [`docs/README.md`](README.md) |

## 10. Ethics, limits and lessons

- **Ethics.** Copyrighted training MIDI and test songs are never published. The targets are broad genres, never artists, and there are no voice models. The site uploads nothing. MusicGen's weights are non-commercial, so the project is too. Full table: [`team-document/07_ETHICS.md`](team-document/07_ETHICS.md).
- **Limits.**
  - The VAE learnt from synthesised audio and its vocoder blurs the sound.
  - The Orchestra GPT needs a clear melody and knows only major and minor chords.
  - The gallery has one clip per direction, and there is no blind listening test yet.
- **Lessons.**
  - Separate what is played from how it sounds before transferring.
  - Teach one thing at a time, and test with a wrong input.
  - Measure both sides of the trade-off, then listen.
  - As a team: integrate early, and store the settings with every output.

  More in [`team-document/08_LESSONS_LEARNED.md`](team-document/08_LESSONS_LEARNED.md).

## 11. Team

| Member | Part |
|---|---|
| David | Website, the VAE in the browser, deployment |
| William | Orchestra GPT |
| *(to complete)* | VAE, ACE-Step + LoRA, MusicGen, data, presentation |

## 12. Still to complete before submitting

- The ACE-Step + LoRA and MusicGen results and settings, and their notebook links: from the teammates' notebooks.
- The team's names and roles (here, in the report §13 and on the deck's closing slide).
- A listen to every example on the site before presenting.
