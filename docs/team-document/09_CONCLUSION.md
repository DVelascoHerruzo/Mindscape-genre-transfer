# Conclusion

We set out to transfer the style of one musical genre onto a piece while keeping its melody and structure. We built it **four ways**, one per kind of model in the course:

| Approach | What we did | Works on | What it shows |
|---|---|---|---|
| **VAE** | Designed and trained from scratch (8.05 M parameters) | Spectrograms (sound) | Style can be separated from content inside a network we built: a content code keeps the notes, a style code holds the sound of the genre |
| **ACE-Step 1.5 + LoRA** | Fine-tuned a 2 B-parameter latent diffusion model with LoRA | Audio latents | A large pretrained model can be adapted to our genres cheaply, by training small low-rank adapters instead of the whole model |
| **MusicGen-Melody** | Used as released, conditioned on the melody and a genre caption | Audio tokens | Conditioning on the melody's chromagram re-composes the piece in the new genre instead of editing its sound |
| **Orchestra GPT** | Designed and trained from scratch (3.47 M parameters) | Notes (symbolic) | With no paired data, self-supervision works: take the tune and chords out of real scores, and train a GPT to write the orchestra back |

**What worked:**
- **The VAE** closes most of the gap between doing nothing and the re-instrumented references on held-out pieces. Its combined test score is **0.371**, against **0.143** for the unchanged input and **0.471** for the references. It runs live in a web browser.
- **The orchestra GPT** keeps **95%** of the tune on unseen classical music. It writes parts that match real composers on chord fit (0.747 vs 0.749), silence and instrument balance, where a simple rule is too tidy.
- **The large pretrained models** sound the most like real recordings, at the cost of a GPU and less control over what is kept.

**What did not work, or not yet:**
- **The VAE** learnt from synthesised MIDI audio, so it is weaker on real recordings. Its Griffin-Lim vocoder limits the sound quality.
- **The orchestra GPT** depends on hearing the singer correctly (15–20% of the notes are missed). It knows only major and minor chords on a 4/4 grid.
- **Training both things at once** made the GPT copy its memory and ignore the tune, until we taught the tune first.
- **No blind listening test yet**, and few clips per direction for the audio models.

**The main lesson.** Genre transfer is a **trade-off** between sounding like the new genre and still being the same piece. It has to be measured on both axes, against a floor (do nothing, or a simple rule) and a ceiling (real music). Every one of our approaches has a control for this trade-off:
- the VAE's style mix;
- ACE-Step's cover strength;
- MusicGen's guidance;
- the orchestra GPT's choice among 16 candidates.

Small models we build ourselves teach us *why* a transfer works and can run anywhere. Large pretrained models give the most convincing sound. A real product would combine both: a small model on the device for instant, private previews, and a large model on a GPU for the final render.
