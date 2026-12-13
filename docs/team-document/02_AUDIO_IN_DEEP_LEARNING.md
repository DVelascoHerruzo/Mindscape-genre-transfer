# Audio in deep learning: four ways to give music to a network

Before a network can change music, music has to become numbers. There are four common representations. Each of our approaches uses a different one, and each needs its own way back to sound.

| Representation | What it is | Size | Used by | Back to sound |
|---|---|---|---|---|
| **Waveform** | The raw samples of the recording | 44,100 numbers per second | Every approach takes it in and gives it back | — |
| **Log-mel spectrogram** | The energy in each frequency band over time: an image of the sound | 128 bands × ≈86 frames per second | **VAE** | Griffin-Lim (a phase-recovery algorithm) |
| **Learnt latents and tokens** | A pretrained autoencoder compresses the audio, so a large model can generate it | ACE-Step: 64 numbers × 25 per second · MusicGen: 4 streams × 50 tokens per second | **ACE-Step 1.5**, **MusicGen-Melody** | Each model's own audio decoder |
| **Symbolic (notes)** | The notes themselves, written as words: when, which instrument and pitch, how long | e.g. `pos4 · strings60 · len4` | **Orchestra GPT** | A soundfont synthesiser (FluidSynth) |

## Why this matters for genre transfer

- **The waveform is complete but far too long.** A 30 s clip is 1.3 million numbers, so every model works on a shorter representation.
- **A spectrogram separates "what" from "how" only partly.** Notes appear as lines and instruments as their patterns of harmonics. Our VAE is built to pull these two apart (section 03).
- **Learnt codes let large models sound real.** The audio decoders of ACE-Step and MusicGen were trained on large amounts of music, so their outputs sound like recordings. But we cannot see inside the codes, and we cannot train these models from scratch.
- **Notes make the content explicit.** In symbolic form, the melody and the chords are known exactly, so a model can be told to keep them. The cost is the path back to sound: a synthesiser is less realistic than a recording, and reading the notes out of a real song is itself error-prone.

## The course link

- The **VAE** treats a spectrogram like the images of the Fashion-MNIST VAE (sessions 10–11).
- **ACE-Step** treats audio latents like the image latents of Stable Diffusion (session 23).
- **MusicGen** and the **Orchestra GPT** treat audio tokens or note tokens like the words of the course's mini-GPT (sessions 17 and 21).
