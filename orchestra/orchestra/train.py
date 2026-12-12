"""STEP 2 · MODEL SELECTION, TRAINING AND VALIDATION.

The model: a small GPT. It reads 4 chords, the tune and what it wrote just before, and writes the next 2 bars word by word.

Lesson 1, follow the tune and the chords. Which size is best? Successive halving lets the data decide:
    4 sizes train to step 300    -> keep the best 2
    2 sizes train to step 900    -> keep the best 1
    1 size  trains to step 3000
"Best" = lowest validation loss: how surprised the model is by music from pieces it never trained on.

Lesson 2, flow on from what you wrote before: 4000 more steps, now with memory.
(Both lessons at once failed: the model copied its memory and ignored the tune.)
"""
import json
import math
import pickle
import random
import time

import torch
from transformers import GPT2Config, GPT2LMHeadModel

from .data import ID, MAX_LEN, VOCAB, WORK, decode, encode

DEVICE = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
SIZES = {"tiny": (2, 128), "deep": (4, 128), "wide": (2, 256), "big": (4, 256)}  # (layers, width)
ROUNDS = [300, 900, 3000]                   # lesson 1
MEMORY_STEPS, MEMORY_PARTS = 4000, 20       # lesson 2
RATE = 3e-4                                 # learning rate
BATCH = 16


def new_model(size):
    layers, width = SIZES[size]
    config = GPT2Config(vocab_size=len(VOCAB), n_positions=MAX_LEN, n_layer=layers, n_embd=width, n_head=width // 64,
                        bos_token_id=ID["ORCHESTRA"], eos_token_id=ID["END"], pad_token_id=ID["PAD"])
    return GPT2LMHeadModel(config).to(DEVICE)


def loss(model, examples, memory, rng=None):
    """Average loss on the orchestra words only: the prompt is given, not predicted. With rng: in random keys (more data for free)."""
    pairs = [encode(ex if memory else {**ex, "before": []}, rng.randint(-5, 6) if rng else 0) for ex in examples]
    width = -(-max(len(p) + len(t) for p, t in pairs) // 64) * 64  # rounded up: few different sizes = faster on the GPU
    ids = torch.zeros(len(pairs), width, dtype=torch.long)  # 0 = PAD
    labels = torch.full_like(ids, -100)                     # -100 = not scored
    for row, (p, t) in enumerate(pairs):
        ids[row, :len(p) + len(t)] = torch.tensor(p + t)
        labels[row, len(p):len(p) + len(t)] = torch.tensor(t)
    return model(input_ids=ids.to(DEVICE), labels=labels.to(DEVICE)).loss  # no mask needed: GPT only looks back, the PADs are at the end


@torch.no_grad()
def val_loss(model, examples, memory=True):
    model.eval()
    losses = [loss(model, examples[i:i + BATCH], memory).item() for i in range(0, len(examples), BATCH)]
    model.train()
    return sum(losses) / len(losses)


def load():
    saved = torch.load(WORK / "model.pt", map_location=DEVICE)
    model = new_model(saved["size"])
    model.load_state_dict(saved["weights"])
    return model.eval()


@torch.no_grad()
def write(model, prompt_ids, versions=1):
    """The model writes the orchestra for one 2-bar chunk, in several versions."""
    if len(prompt_ids) > MAX_LEN - 32:
        return [[]] * versions  # tune too busy: no room left to write
    x = torch.tensor([prompt_ids] * versions, device=DEVICE)
    out = model.generate(x, attention_mask=torch.ones_like(x), do_sample=True, top_p=0.9, max_new_tokens=MAX_LEN - len(prompt_ids),
                         eos_token_id=ID["END"], pad_token_id=ID["PAD"])
    return [decode(version[len(prompt_ids):].tolist()) for version in out]


def batch(examples, rng):
    """16 random examples of similar length: less padding, so about twice as fast."""
    pool = sorted(rng.sample(examples, 4 * BATCH), key=lambda ex: len(ex["before"]) + len(ex["tune"]) + len(ex["orchestra"]))
    start = rng.randrange(4) * BATCH
    return pool[start:start + BATCH]


def learn(model, examples, steps, memory, opt, rng):
    """Train for some steps, on examples in random keys."""
    for _ in range(steps):
        loss(model, batch(examples, rng), memory, rng).backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        opt.zero_grad()


def add_memory(model, data, val, log, size):
    """Lesson 2. The learning rate starts low (don't forget lesson 1) and ends low (settle down)."""
    opt, rng = torch.optim.AdamW(model.parameters()), random.Random(1)
    for part in range(MEMORY_PARTS):
        for group in opt.param_groups:
            group["lr"] = RATE * math.sin(math.pi * (part + 1) / (MEMORY_PARTS + 1))
        learn(model, data, MEMORY_STEPS // MEMORY_PARTS, True, opt, rng)
        if (part + 1) % 5 == 0:
            report(log, size, ROUNDS[-1] + (part + 1) * MEMORY_STEPS // MEMORY_PARTS, val_loss(model, val, True))


def report(log, size, step, val):
    log.append({"size": size, "step": step, "val_loss": round(val, 3)})
    print(f"{size:5s} step {step:5d}  validation loss {val:.3f}  ({time.strftime('%H:%M')})", flush=True)


def save(model, size, log):
    torch.save({"size": size, "weights": model.state_dict()}, WORK / "model.pt")
    json.dump(log, open(WORK / "training.json", "w"), indent=1)


def main():
    data = pickle.load(open(WORK / "data.pkl", "rb"))
    val, log, runs = random.Random(0).sample(data["val"], 256), [], []
    for size in SIZES:
        torch.manual_seed(0)
        model = new_model(size)
        runs.append({"size": size, "model": model, "opt": torch.optim.AdamW(model.parameters(), lr=RATE), "rng": random.Random(0)})
    for start, end in zip([0, *ROUNDS], ROUNDS):
        for run in runs:
            learn(run["model"], data["train"], end - start, False, run["opt"], run["rng"])
            run["val"] = val_loss(run["model"], val, False)
            report(log, run["size"], end, run["val"])
        runs = sorted(runs, key=lambda r: r["val"])[:max(1, len(runs) // 2)]  # keep the best half
    best = runs[0]
    add_memory(best["model"], data["train"], val, log, best["size"])
    save(best["model"], best["size"], log)
