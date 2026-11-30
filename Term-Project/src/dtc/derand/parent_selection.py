"""Pluggable parent-selection strategies: the paper's random choice and deterministic replacements."""

import random
from typing import Protocol

from dtc.derand.hashing import hash64


class ParentSelector(Protocol):
    def select(self, sender: int, layer: int, size: int, round: int) -> int:
        """Pick which of the `size` processors in `layer` receives a coin; return an index in [0, size)."""
        ...


class RandomParent:
    """The paper's choice: uniformly at random. Its choices are unpredictable, so it has no `peek`."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng

    def select(self, sender: int, layer: int, size: int, round: int) -> int:
        return self.rng.randrange(size)


class _CountingSelector:
    """Shared state for deterministic selectors: how many coins each sender has sent per layer.

    Counters persist across rounds, so pointers do not re-align at every round start.
    `peek` returns the next choice without changing state, which is what an adversary
    that knows the rule can compute; `select` returns the same value and advances.
    """

    def __init__(self) -> None:
        self._count: dict[tuple[int, int], int] = {}

    def _sent(self, sender: int, layer: int) -> int:
        return self._count.get((sender, layer), 0)

    def peek(self, sender: int, layer: int, size: int, round: int) -> int:
        raise NotImplementedError

    def select(self, sender: int, layer: int, size: int, round: int) -> int:
        choice = self.peek(sender, layer, size, round)
        self._advance(sender, layer, size, choice)
        return choice

    def _advance(self, sender: int, layer: int, size: int, choice: int) -> None:
        key = (sender, layer)
        self._count[key] = self._count.get(key, 0) + 1


class RoundRobinParent(_CountingSelector):
    """Each sender cycles through the parents in order, starting at parent 0."""

    def peek(self, sender: int, layer: int, size: int, round: int) -> int:
        return self._sent(sender, layer) % size


class StaggeredRoundRobinParent(_CountingSelector):
    """Round-robin with each sender's pointer starting at its own id, so senders are not aligned."""

    def peek(self, sender: int, layer: int, size: int, round: int) -> int:
        return (sender + self._sent(sender, layer)) % size


class HashedParent(_CountingSelector):
    """Parent = fixed hash of (sender, coin index, layer, round): pseudo-random but fully known."""

    def peek(self, sender: int, layer: int, size: int, round: int) -> int:
        return hash64(sender, self._sent(sender, layer), layer, round) % size


class LoadFeedbackParent(_CountingSelector):
    """Deterministic "two choices": of two hashed candidates, the one this sender used less.

    A sender only observes the coins it has sent itself, so "load" means how many coins it has
    already sent to each candidate; ties go to the first candidate.
    """

    def __init__(self) -> None:
        super().__init__()
        self._to_parent: dict[tuple[int, int, int], int] = {}

    def peek(self, sender: int, layer: int, size: int, round: int) -> int:
        sent = self._sent(sender, layer)
        first = hash64(sender, sent, layer, round, 1) % size
        second = hash64(sender, sent, layer, round, 2) % size
        if self._to_parent.get((sender, layer, second), 0) < self._to_parent.get((sender, layer, first), 0):
            return second
        return first

    def _advance(self, sender: int, layer: int, size: int, choice: int) -> None:
        super()._advance(sender, layer, size, choice)
        key = (sender, layer, choice)
        self._to_parent[key] = self._to_parent.get(key, 0) + 1
