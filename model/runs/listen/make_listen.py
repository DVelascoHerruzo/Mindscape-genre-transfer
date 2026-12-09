"""Builds runs/listen/index.html: a local page to hear and see what the VAE does.

    cd model && python runs/listen/make_listen.py      (needs ffmpeg on PATH)
"""
import csv
import html
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from vae import audio, midi, prepare, render, vocoder
from vae.config import DATA_DIR, RUNS_DIR

OUT = RUNS_DIR / "listen"
FIRST = {"classical->pop": "classical_2293", "pop->classical": "pop_midi_dataset_midi_dataset_x_16"}
FOLDER = {"classical->pop": "classical_to_pop_0", "pop->classical": "pop_to_classical_0"}
meta = {r["id"]: r for r in csv.DictReader(open(DATA_DIR / "raw" / "musicnet_metadata.csv", encoding="utf-8"))}
(OUT / "img").mkdir(parents=True, exist_ok=True)
(OUT / "audio").mkdir(parents=True, exist_ok=True)


def mel_png(wav_path, png, title):
    mel = audio.log_mel(audio.read_audio(wav_path, 10))
    fig, ax = plt.subplots(figsize=(3.2, 1.7))
    ax.imshow(mel, origin="lower", aspect="auto", vmin=-11.5, vmax=1, cmap="magma")
    ax.set_title(title, fontsize=8)
    ax.set_xticks([])
    ax.set_yticks([])
    fig.tight_layout(pad=0.2)
    fig.savefig(OUT / "img" / png, dpi=110)
    plt.close(fig)
    return "img/" + png


def scores(run, piece, direction, method):
    for r in json.load(open(RUNS_DIR / run / "eval_val" / "metrics.json"))["rows"]:
        if r["id"] == piece and r["direction"] == direction and r["method"] == method:
            return r
    raise KeyError((run, piece, direction, method))


def card(title, note, wav, png, row=None):
    numbers = ""
    if row:
        numbers = (f'<div class="nums"><span>genre <b>{row["probe"]:.2f}</b></span>'
                   f'<span>notes <b>{row["chroma"]:.2f}</b></span></div>')
    return (f'<figure><figcaption><b>{html.escape(title)}</b><br><small>{html.escape(note)}</small></figcaption>'
            f'<img src="{png}" alt="mel spectrogram of {html.escape(title)}">'
            f'<audio controls preload="none" src="{wav}"></audio>{numbers}</figure>')


def clip(run, direction, method, title, note, png):
    """Uses the BigVGAN export when the run has one, else Griffin-Lim (marked GL)."""
    folder = "audio_bigvgan" if (RUNS_DIR / run / "eval_val/audio_bigvgan").exists() else "audio"
    if folder == "audio":
        note += " [Griffin-Lim]"
    wav = RUNS_DIR / run / "eval_val" / folder / FOLDER[direction] / f"{method}.wav"
    row = None if method.startswith("reference") else scores(run, FIRST[direction], direction, method)
    return card(title, note, f"../{run}/eval_val/{folder}/{FOLDER[direction]}/{method}.wav", mel_png(wav, png, title), row)


# 1. why a synth (the real recording is MusicNet test_data/2191.wav, saved as audio/source_real.wav)
found = prepare.load_sources(DATA_DIR / "raw")
score = next(s for i, _, s in found["classical"] if i == "2191")
excerpt = midi.excerpt(score, 0, 10)
fig, ax = plt.subplots(figsize=(7, 2.2))
for n in excerpt.notes:
    ax.plot([n.start, n.end], [n.pitch, n.pitch], lw=4, color="#c0392b", solid_capstyle="butt")
ax.set_xlabel("seconds")
ax.set_ylabel("pitch (MIDI number)")
ax.set_title("What a MIDI file contains: just notes (start, end, pitch, instrument). No sound.", fontsize=9)
fig.tight_layout()
fig.savefig(OUT / "img" / "midi_notes.png", dpi=110)
plt.close(fig)
real = OUT / "audio" / "source_real.wav"
why = []
if real.exists():
    audio.write_wav(OUT / "audio" / "bach_real.wav", audio.trim_and_level(audio.read_audio(real, 10)))
    why.append(card("Real recording", "a violinist; MusicNet's audio. Not used for training.", "audio/bach_real.wav",
                    mel_png(OUT / "audio" / "bach_real.wav", "bach_real.png", "real recording")))
audio.write_wav(OUT / "audio" / "bach_rendered.wav", audio.trim_and_level(render.render(excerpt)))
why.append(card("Same notes, played by our synth", "FluidSynth reading the MIDI. This is what the VAE trains on.",
                "audio/bach_rendered.wav",
                mel_png(OUT / "audio" / "bach_rendered.wav", "bach_rendered.png", "synth render")))
# the same mel picture turned back into sound two ways
rendered = audio.read_audio(OUT / "audio" / "bach_rendered.wav", 10)
mel = audio.log_mel(rendered)
audio.write_wav(OUT / "audio" / "bach_griffinlim.wav", vocoder.mel_to_audio(mel, "griffin-lim"))
vocoders = [card("Original synth audio", "what the mel was made from", "audio/bach_rendered.wav", "img/bach_rendered.png"),
            card("Griffin-Lim", "simple algorithm, no training. Used for the scores.", "audio/bach_griffinlim.wav",
                 mel_png(OUT / "audio" / "bach_griffinlim.wav", "bach_griffinlim.png", "Griffin-Lim"))]
if vocoder.available():
    audio.write_wav(OUT / "audio" / "bach_bigvgan.wav", vocoder.mel_to_audio(mel, "bigvgan"))
    vocoders.append(card("BigVGAN", "neural vocoder (NVIDIA). Used for listening.", "audio/bach_bigvgan.wav",
                         mel_png(OUT / "audio" / "bach_bigvgan.wav", "bach_bigvgan.png", "BigVGAN")))
m = meta["2191"]
bach = f'{m["composer"]}, {m["composition"]}, {m["movement"]} (MusicNet #2191)'

# 3. per direction: strength, beta, paired training
sections = []
for direction, piece in FIRST.items():
    tag = direction.replace("->", "_to_")
    if piece.startswith("classical"):
        mm = meta[piece.split("_")[1]]
        name = f'{mm["composer"]}, {mm["composition"]}, {mm["movement"]} (MusicNet #{piece.split("_")[1]})'
    else:
        name = "Pop file x (16).mid from the Kaggle set (song not named in the dataset)"
    answer = clip("v1", direction, "reference_1", "A valid answer",
                  "same notes on real target-genre instruments (1 of 5)", f"{tag}_ref.png")
    source = clip("v1", direction, "unchanged", "Input", "what goes in", f"{tag}_in.png")

    strength_cards = [source]
    for s, note in (("0.00", "rebuild only, no style change"), ("0.33", "a third of the way"),
                    ("0.66", "two thirds"), ("1.00", "the target genre's average style")):
        strength_cards.append(clip("v1", direction, f"vae_{s}", f"Strength {s}", note, f"{tag}_s{s}.png"))
    strength_cards.append(answer)

    beta_cards = [clip(run, direction, "vae_1.00", title, note, f"{tag}_{run}.png") for run, title, note in (
        ("ae_s0", "No KL (plain autoencoder)", "beta 0, no genre classifier"),
        ("b01_s0", "Beta 0.01", "weak squeeze"),
        ("b05_s0", "Beta 0.05", "medium squeeze"),
        ("b10_s0", "Beta 0.10 (chosen, = v1)", "strong squeeze"))]

    paired_cards = [source] + [clip(run, direction, method, title, note, f"{tag}_{run}_{method}.png")
                               for run, method, title, note in (
        ("v1", "vae_1.00", "v1", "reconstruction only, average style"),
        ("v2", "vae_1.00", "v2, average style", "paired training"),
        ("v2", "example_1.00", "v2, one real piece's style", "paired training + real example"))] + [answer]

    pretty = direction.replace("->", " → ")
    sections.append(
        f'<h3>{pretty}</h3><p class="src">Input piece: {html.escape(name)} (validation set, never trained on)</p>'
        f'<h4>Strength: same model (v1), same input, knob turned up</h4><div class="row">{"".join(strength_cards)}</div>'
        f'<h4>Beta: four different trained models, all at strength 1</h4><div class="row">{"".join(beta_cards)}</div>'
        f'<h4>Paired training (v2), all at strength 1</h4><div class="row">{"".join(paired_cards)}</div>'
    )

page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>VAE listening page</title>
<style>
:root {{ --bg:#fafafa; --fg:#1d1d1f; --card:#fff; --line:#ddd; --muted:#666; --accent:#c0392b; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#141414; --fg:#eee; --card:#1f1f1f; --line:#333; --muted:#aaa; }} }}
body {{ background:var(--bg); color:var(--fg); font:15px/1.5 system-ui, sans-serif; margin:0 auto; max-width:1500px; padding:16px; }}
h2 {{ border-top:2px solid var(--line); padding-top:18px; margin-top:34px; }}
.row {{ display:flex; flex-wrap:wrap; gap:10px; }}
figure {{ background:var(--card); border:1px solid var(--line); border-radius:8px; margin:0; padding:8px; width:220px; }}
figure img {{ width:100%; border-radius:4px; display:block; margin:6px 0; }}
audio {{ width:100%; }}
small, .src {{ color:var(--muted); }}
.nums {{ display:flex; justify-content:space-between; font-size:13px; margin-top:4px; }}
pre {{ background:var(--card); border:1px solid var(--line); padding:12px; border-radius:8px; overflow-x:auto; }}
.box {{ background:var(--card); border-left:4px solid var(--accent); padding:10px 14px; border-radius:4px; }}
</style></head><body>
<h1>What the VAE does, by ear</h1>
<p class="box">All clips are 10 seconds. The pictures are mel spectrograms: time left to right, pitch bottom to top,
brightness = loudness. <b>genre</b> = how much the independent judge thinks it is the target genre (0–1).
<b>notes</b> = how much the tune matches the input (1 = identical, 0.04 = an unrelated song, ~0.7 = a perfect instrument swap).
v1 and v2 clips use BigVGAN to turn pictures back into sound; older runs use Griffin-Lim, which sounds "phasey".</p>

<h2>1. Why a synthesizer?</h2>
<img src="img/midi_notes.png" alt="piano roll of the MIDI notes" style="max-width:700px;width:100%">
<p>{html.escape(bach)}. A MIDI file is a list of notes like the picture above, with no sound in it. The VAE learns from
<i>sound pictures</i> (mels), so the notes have to be played first. The pop set is MIDI-only, so we play both
genres with the same synth, so the model can't tell them apart just by "real vs synthetic".</p>
<div class="row">{"".join(why)}</div>

<h2>Picture back to sound: the vocoder</h2>
<p>The VAE outputs a mel picture, which has loudness per pitch but no <i>phase</i> (how the waves line up).
A vocoder has to fill that in. Griffin-Lim guesses it by trial and error, which sounds phasey and metallic.
BigVGAN learned it from lots of real audio. Same picture, three ways:</p>
<div class="row">{"".join(vocoders)}</div>
<p class="src">Clips below marked [Griffin-Lim] come from older runs that were never re-exported. Scores always use Griffin-Lim, so they compare across runs.</p>

<h2>2. The flow</h2>
<pre>
MIDI notes ──► FluidSynth ──► audio ──► mel picture (128 × time)
                                              │
                    ┌─────────────────────────┴───────────────────────┐
                    ▼                                                 ▼
          content encoder: WHAT is played                 style encoder: HOW it sounds
          (32 numbers every 46 ms)                        (32 numbers per 3 s window)
                    │                                                 │
                    │                  move it toward a target style by "strength":
                    │                  the genre average, or one real piece (v2 --example)
                    ▼                                                 ▼
                    └──────────────────────► decoder ◄────────────────┘
                                               │
                                     new mel picture ──► BigVGAN (or Griffin-Lim) ──► audio
</pre>

<h2>3. Hear it</h2>
{"".join(sections)}
</body></html>"""
(OUT / "index.html").write_text(page, encoding="utf-8")
print("wrote", OUT / "index.html")
