# Documents

Start with **[`PROJECT_OVERVIEW.md`](PROJECT_OVERVIEW.md)**: the whole project on one page.

The folders follow the brief's three deliverables (a written document, the code, a presentation) and the order in which the project happened.

```
docs/
├── README.md                ← this map
├── PROJECT_OVERVIEW.md      ← the whole project on one page: start here
├── REPORT.md                ← the full report: every step of the brief, for each of the four approaches
├── team-document/           ← the sections for the team's written document, in its order (see its README)
├── literature/              ← the literature review (step 1 of the brief)
├── planning/                ← how the project was planned (history, kept as it was)
└── engineering/             ← rules for the code and the site, and the guide for AI assistants
```

## Which document for what

| I want to… | Read |
|---|---|
| Understand the whole project quickly | [`PROJECT_OVERVIEW.md`](PROJECT_OVERVIEW.md) |
| Read the full write-up (data, architectures, experiments, embeddings, evaluation, ethics, references) | [`REPORT.md`](REPORT.md) |
| Paste a section into the team's written document | [`team-document/`](team-document/) |
| Read the literature review | [`literature/LITERATURE_REVIEW.md`](literature/LITERATURE_REVIEW.md) (84 sources) · [summary](literature/LIT_REVIEW_SUMMARY.md) · [extended, 157 sources](literature/LITERATURE_REVIEW_Extended.md) |
| See how the project was planned | [`planning/Advanced AI Project.md`](planning/Advanced%20AI%20Project.md) (the team's plan) · [`planning/PLANNING_SUMMARY.md`](planning/PLANNING_SUMMARY.md) (plan v3, November) |
| Change the site, the models' names or the gallery | [`engineering/CONSTITUTION.md`](engineering/CONSTITUTION.md), then [`../site/README.md`](../site/README.md) |
| Work on the repository with an AI assistant | [`engineering/AGENTS.md`](engineering/AGENTS.md) |

## The approaches' own documents

These stay next to their code:

| Approach | Document |
|---|---|
| VAE | [`model/README.md`](../model/README.md): every run and result |
| Orchestra GPT | [`orchestra/README.md`](../orchestra/README.md), [`orchestra/LIMITATIONS.md`](../orchestra/LIMITATIONS.md), [`music_to_orchestra.ipynb`](../orchestra/music_to_orchestra.ipynb) |
| ACE-Step + LoRA, MusicGen | the team's notebooks (links in [`team-document/10_CODE_AND_NOTEBOOKS.md`](team-document/10_CODE_AND_NOTEBOOKS.md), *to complete*) |
| Website | [`site/README.md`](../site/README.md) |
| The Mindscape app (the site + all four models on your GPU) | [`app/README.md`](../app/README.md), [`server/README.md`](../server/README.md) |

**Planning documents are history.** `planning/` and the literature review were written in November 2026, before the models existed (for example, they plan classical ↔ rock). They are kept unchanged. What was actually built is described in the overview and the report.
