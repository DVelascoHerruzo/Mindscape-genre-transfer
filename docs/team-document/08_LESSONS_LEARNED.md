# Lessons learned

## About the models

1. **Separate first, then transfer.** Style transfer works when the model is forced to keep *what is played* apart from *how it sounds*.
   - In the VAE, the content code loses its tone colour by design, and the decoder only gets the sound back through the style code.
   - In the orchestra GPT, the tune and the chords are given, and the model only writes the orchestra.
2. **Paired examples teach transfer.** The VAE started changing instruments, instead of copying them, only after half of its training examples were the same notes played by another genre's instruments.
3. **Teach one thing at a time.** Trained on following the tune and on continuing from memory at once, the orchestra GPT took a shortcut: it copied its memory and ignored the tune (0.28 of the tune kept, and 0.21 even with a wrong tune). Tune first, then memory: 0.96.
4. **Test with a wrong input.** Giving the orchestra GPT a *wrong* tune showed that it was not listening to the tune at all. A good score alone would have hidden that.
5. **Let the data choose the model size.** Successive halving (4 sizes → 2 → 1, on validation loss) picked the orchestra GPT's size in a fraction of the time of training all four to the end.
6. **Small models can be enough.** Our two models trained from scratch have 8 M and 3.5 M parameters. They train in minutes to an hour on a laptop, and one of them runs in a web browser.

## About evaluation

7. **Measure both sides of the trade-off.** "Sounds like the new genre" and "is still the same piece" pull against each other. One number hides which one a model gave up.
8. **Always compare with a floor and a ceiling.** Unchanged input and EQ matching (VAE), and a simple rule (orchestra GPT), show how much the model really adds. Real music shows how far it can still go.
9. **Scores and ears disagree, so listen.** For the orchestra GPT, the melody detector with the best score (CREPE, 0.75) sounded worse than Basic Pitch. Most fixes in the song pipeline came from listening, one change at a time: one lead instrument, held notes, the loudest voice, a flute instead of an oboe.
10. **Check the judge too.** The VAE's first genre judge could not hear classical timbre through the decoder's blur. A second, blur-robust judge was needed, and it was labelled as added afterwards.

## About the project and the team

11. **Every number needs a source.** The presentation, the report and the site quote only results that are stored in the repository or the team's notebooks. Numbers that cannot be traced are left out.
12. **Store the settings with the outputs.** The ACE-Step and MusicGen examples were saved without their settings, so they are hard to reproduce. Every render should save its settings next to the audio.
13. **Agree on shared names early.** One file (`site/js/config.js`) and one document (`docs/engineering/CONSTITUTION.md`) for genres, presets and model ids kept the site, the server and the reports consistent.
14. **Plan for copyright from the start.** Pop songs and commercial MIDI are the most natural test material, and they are exactly what cannot be published. We kept them out of the repository and the site, and chose GTZAN excerpts and public-domain classical music for what we show.
15. **Integrate early.** The orchestra GPT lived on its own branch until the end, and it nearly missed the report, the site and the presentation. Merging each approach into the shared branch as soon as it works keeps everyone's part visible.
