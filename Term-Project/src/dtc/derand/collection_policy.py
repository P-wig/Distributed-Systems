"""When RingRand starts a Collection: the paper's random rule and deterministic replacements."""

import math
import random
from typing import Protocol

from dtc.derand.hashing import MASK, hash64


class CollectionPolicy(Protocol):
    def should_start(self, pid: int, w_hat: int, round: int) -> bool:
        """Called after processor `pid` receives a trigger."""
        ...


class RandomCollection:
    """The paper's rule: start a Collection with probability 8 log2(n) / w_hat."""

    def __init__(self, n: int, rng: random.Random) -> None:
        self.rng = rng
        self.numerator = 8 * math.log2(max(n, 2))

    def should_start(self, pid: int, w_hat: int, round: int) -> bool:
        return self.rng.random() < self.numerator / w_hat


class _LocalCountPolicy:
    """Shared state for deterministic policies: triggers each processor received this round.

    A processor's count restarts whenever it is in a new round. `peek` says whether the next
    trigger would start a Collection without changing state (an adversary can compute this);
    `should_start` is called once per trigger and advances the count.
    """

    def __init__(self, n: int) -> None:
        self.n = n
        self._round = [-1] * n
        self._count = [0] * n

    def _next_count(self, pid: int, round: int) -> int:
        return self._count[pid] + 1 if self._round[pid] == round else 1

    def _decide(self, pid: int, count: int, w_hat: int, round: int) -> bool:
        raise NotImplementedError

    def peek(self, pid: int, w_hat: int, round: int) -> bool:
        return self._decide(pid, self._next_count(pid, round), w_hat, round)

    def should_start(self, pid: int, w_hat: int, round: int) -> bool:
        count = self._next_count(pid, round)
        self._round[pid] = round
        self._count[pid] = count
        return self._decide(pid, count, w_hat, round)


class EveryKthCollection(_LocalCountPolicy):
    """Start a Collection on every k-th local trigger, with k = floor(w_hat / 2n) (at least 1).

    Exact: in the second half of a round some processor must receive k consecutive local
    triggers (pigeonhole, since k - 1 < w_hat / 2n), so a Collection that sees at least half of
    w_hat always fires before all remaining triggers arrive. With `staggered`, processor `i`
    starts its count at offset i*k/n, which keeps the guarantee but spreads Collections out.
    """

    def __init__(self, n: int, staggered: bool = False) -> None:
        super().__init__(n)
        self.staggered = staggered

    def _decide(self, pid: int, count: int, w_hat: int, round: int) -> bool:
        k = max(1, w_hat // (2 * self.n))
        offset = (pid * k) // self.n if self.staggered else 0
        return (count + offset) % k == 0


class HashedCollection(_LocalCountPolicy):
    """Start a Collection when a fixed hash of (pid, local count, round) falls below the paper's
    probability 8 log2(n) / w_hat. Pseudo-random, but fully determined, so an adversary can predict it."""

    def __init__(self, n: int) -> None:
        super().__init__(n)
        self.numerator = 8 * math.log2(max(n, 2))

    def _decide(self, pid: int, count: int, w_hat: int, round: int) -> bool:
        threshold = min(1.0, self.numerator / w_hat) * (MASK + 1)
        return hash64(pid, count, round) < threshold
