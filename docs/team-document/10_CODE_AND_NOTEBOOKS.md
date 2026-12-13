# Notebooks and code

**Repository:** <https://github.com/DVelascoHerruzo/Mindscape-genre-transfer>
**Live site:** <https://dvelascoherruzo.github.io/Mindscape-genre-transfer/>

| Approach | Author | Code | Notebook / results | Data and weights |
|---|---|---|---|---|
| **VAE** | *(to complete)* | [`model/vae/`](../../model/vae/) (data, model, training, evaluation, ONNX export); in the browser: [`site/js/vae/`](../../site/js/vae/) | [`model/README.md`](../../model/README.md) (every run and result) | MIDI not published (copyright); the exported model is in `site/models/vae/` |
| **ACE-Step 1.5 + LoRA** | *(to complete)* | *(to complete: notebook link)* | *(to complete: settings, LoRA training data, results)* | 12 example renders: `site/demo/audio/<clip>/ace-step-lora_<genre>.mp3` |
| **MusicGen-Melody** | *(to complete)* | *(to complete: notebook link)* | *(to complete: settings, results)* | 12 example renders: `site/demo/audio/<clip>/musicgen_<genre>.mp3` |
| **Orchestra GPT** | William | [`orchestra/`](../../orchestra/) (Python package: `orchestra data / train / evaluate / compose`) | [`orchestra/music_to_orchestra.ipynb`](../../orchestra/music_to_orchestra.ipynb), [`orchestra/work/training.json`](../../orchestra/work/training.json), [`orchestra/work/test.json`](../../orchestra/work/test.json) | `orchestra_extras.zip` (songs, outputs, trained model, notebook with audio): from William on request, not public. Site examples: `site/demo/audio/<clip>/orchestra-gpt_classical.mp3`, made by [`scripts/build_orchestra_demo.py`](../../scripts/build_orchestra_demo.py) |
| **Website** | David | [`site/`](../../site/), [`scripts/check_site.py`](../../scripts/check_site.py), [`.github/workflows/`](../../.github/workflows/) | [`site/README.md`](../../site/README.md) | GTZAN demo clips in `site/demo/` |
| **Model server** (experiment tool) | David | [`server/`](../../server/) | [`server/README.md`](../../server/README.md) | none |

Other documents in [`docs/`](../):
- [`REPORT.md`](../REPORT.md), the full project report;
- [`LITERATURE_REVIEW.md`](../literature/LITERATURE_REVIEW.md) (84 references) and its summary;
- [`CONSTITUTION.md`](../engineering/CONSTITUTION.md), the shared names and rules.

> The links point to the repository. The orchestra folder is on the `dev` branch; links on the site point to `prod` and work once `dev` is merged.
