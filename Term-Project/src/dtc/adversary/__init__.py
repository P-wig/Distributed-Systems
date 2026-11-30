"""Adversaries decide which processor receives each trigger."""

import random

from dtc.adversary.adaptive import Adaptive
from dtc.adversary.base import Adversary
from dtc.adversary.oblivious import OBLIVIOUS

ADVERSARIES: dict[str, type[Adversary]] = {**OBLIVIOUS, "adaptive": Adaptive}


def make_adversary(name: str, n: int, w: int, rng: random.Random) -> Adversary:
    try:
        cls = ADVERSARIES[name]
    except KeyError:
        raise KeyError(f"unknown adversary {name!r}; available: {sorted(ADVERSARIES)}") from None
    return cls(n, w, rng)
