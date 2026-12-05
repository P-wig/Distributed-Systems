"""A trial that can be advanced a few triggers at a time, for the interactive demo.

It builds the system exactly as `run_trial` does (via `build_trial`) and delivers triggers the same
way as `run_simulation`, but returns control between steps so a UI can draw the load as it grows.
The adversary can be replaced part-way through; the algorithm's state is kept.
"""

from __future__ import annotations

import time

from dtc.adversary import make_adversary
from dtc.core.rng import make_rng
from dtc.experiments.config import TrialSpec
from dtc.experiments.run import build_trial

CLOCK_CHECK_EVERY = 64  # triggers between clock reads when a time budget is given


class LiveTrial:
    def __init__(self, spec: TrialSpec) -> None:
        self.spec = spec
        self.metrics, self.network, self.algorithm, self.adversary = build_trial(spec)
        self.delivered = 0
        # (triggers delivered when the adversary took over, adversary name)
        self.adversary_history: list[tuple[int, str]] = [(0, spec.adversary)]

    @property
    def adversary_name(self) -> str:
        return self.adversary_history[-1][1]

    @property
    def alert_fired(self) -> bool:
        return self.algorithm.alert_fired

    @property
    def finished(self) -> bool:
        return self.alert_fired or self.delivered >= self.spec.w

    @property
    def status(self) -> str:
        """"running", "alert" (raised the alert), or "missed" (all w triggers delivered, no alert)."""
        if self.alert_fired:
            return "alert"
        return "missed" if self.delivered >= self.spec.w else "running"

    def advance(self, triggers: int, seconds: float | None = None) -> int:
        """Deliver up to `triggers` triggers, stopping early at the alert, at `w`, or after `seconds`.

        Returns how many were delivered.
        """
        limit = min(self.delivered + triggers, self.spec.w)
        start = self.delivered
        deadline = None if seconds is None else time.perf_counter() + seconds
        processors = self.network.processors
        while self.delivered < limit and not self.alert_fired:
            processors[self.adversary.next_node()].on_trigger()
            self.network.deliver_all()
            self.delivered += 1
            if deadline is not None and self.delivered % CLOCK_CHECK_EVERY == 0 and time.perf_counter() >= deadline:
                break
        return self.delivered - start

    def switch_adversary(self, name: str) -> None:
        """Hand the remaining triggers to a new adversary (a fresh one, with its own random stream)."""
        if name == self.adversary_name:
            return
        stream = f"adversary-{len(self.adversary_history)}"
        adversary = make_adversary(name, self.spec.n, self.spec.w, make_rng(self.spec.seed, stream))
        adversary.bind(self.network, self.algorithm)
        self.adversary = adversary
        self.adversary_history.append((self.delivered, name))
