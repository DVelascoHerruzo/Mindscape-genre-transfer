# Introduction and objective

## Introduction

Deep learning can now generate music that sounds like a real recording. A harder question is how to change an *existing* piece: keep what makes it recognisable, and change everything else. This is **musical style transfer**.

Our project is **Mindscape**. It moves a piece of music into another **genre** (classical, jazz, metal or pop) while keeping its melody and structure. We built it four ways, one for each family of generative model studied in the course, and brought them together on a website that anyone can try.

## Objective

The brief (Project II, *Exploring Style Transfer in Music Generation*) asks for "a deep learning-based system that can transfer the style of one piece of music onto another while maintaining structural and melodic coherence", by extracting "the underlying musical elements that define a particular style".

We read **style as genre**. A genre is three things at once:
- **timbre**: the instruments, the production, the sound;
- **composition**: harmony, rhythm patterns, form;
- **performance**: articulation, swing, dynamics.

What must stay is what makes the piece recognisable: the **melody**, the **harmony over time** and the **structure**.

The two goals pull against each other: the harder we push toward the new genre, the less of the original survives. So our objective has two sides, and we measure both:
1. **Sound like the target genre.**
2. **Stay the same piece.**

Every approach we built has a control for this trade-off. On the website it is one control with three presets: *Subtle*, *Balanced* and *Bold*.

## How we followed the brief

| Brief roadmap | What we did |
|---|---|
| 1. Literature review | A short review of 84 sources on music generation and style transfer, sorted by technique family. We took one model from each family that fit our task |
| 2. Data collection and preprocessing | MIDI datasets for our own models (including the brief's suggested classical, pop and metal sources), real recordings (GTZAN) for fine-tuning and for the demo |
| 3. Explore, choose or design, train, tune | Four approaches: two we designed and trained (a VAE and an Orchestra GPT), one we fine-tuned (ACE-Step + LoRA), one used as released (MusicGen-Melody). Each has its own experiments |
| 4. Style embeddings and transfer | The VAE extracts a style code from audio and swaps it; the others carry style in a caption embedding, LoRA weights or learnt weights, and keep the piece through its melody |

The three deliverables are this written document, the code (<https://github.com/DVelascoHerruzo/Mindscape-genre-transfer>) and the presentation. The live site is <https://dvelascoherruzo.github.io/Mindscape-genre-transfer/>.
