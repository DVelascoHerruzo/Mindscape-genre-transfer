"""Leakage-safe splitting: related pieces always land in the same split."""

import random
from collections import Counter

OVERLAP = 0.5  # share of fingerprints two pieces must share to count as related


def group_pieces(keys, fingerprints):
    """Union pieces with the same composition key or substantially the same notes."""
    parent = list(range(len(keys)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(keys)):
        for j in range(i):
            a, b = fingerprints[i], fingerprints[j]
            smaller = min(len(a), len(b))
            if keys[i] == keys[j] or (smaller and len(a & b) >= OVERLAP * smaller):
                parent[root(i)] = root(j)
    return [root(i) for i in range(len(keys))]


def assign_splits(groups, seed, val=0.15, test=0.15):
    sizes = Counter(groups)
    order = sorted(sizes)
    random.Random(seed).shuffle(order)

    room = {"test": round(len(groups) * test), "val": round(len(groups) * val)}
    chosen = {}
    for group in order:
        chosen[group] = "train"
        for name in room:
            if sizes[group] <= room[name]:
                room[name] -= sizes[group]
                chosen[group] = name
                break
    return [chosen[g] for g in groups]
