"""Adaptive adversary that inspects algorithm state to maximize load.

The adversary knows the algorithm and any deterministic rule it uses (the standard assumption
when asking whether a rule is safe), and can see the system's state, but cannot see future
random choices. It plays one of three strategies, chosen from what the algorithm makes predictable:

- herd: if a sender's next coin target is predictable, repeatedly feed the sender whose coin
  would land on the most heavily loaded processor, so coins pile onto one processor;
- dodge: if whether a trigger starts a Collection is predictable, always feed a processor whose
  next trigger does not start one, so that no Collection fires if that can be avoided;
- fallback: if nothing is predictable (the paper's random choices), put every trigger on one
  processor, the most skewed pattern an oblivious adversary can play.
"""

from collections import deque

from dtc.adversary.base import Adversary


class Adaptive(Adversary):
    def __init__(self, n, w, rng) -> None:
        super().__init__(n, w, rng)
        self.network = None
        self.algorithm = None
        self.mode = "fallback"
        self._sender: int | None = None
        self._free: deque[int] = deque(range(n))
        self._rounds_seen = -1
        self._forced = 0

    def bind(self, network, algorithm) -> None:
        self.network = network
        self.algorithm = algorithm
        outcomes = [algorithm.trigger_outcome(pid) for pid in range(self.n)]
        if any(o is not None and o.coin_target is not None for o in outcomes):
            self.mode = "herd"
        elif any(o is not None and o.starts_collection is not None for o in outcomes):
            self.mode = "dodge"

    def next_node(self) -> int:
        if self.mode == "herd":
            return self._herd()
        if self.mode == "dodge":
            return self._dodge()
        return self.n - 1

    def _herd(self) -> int:
        if self._sender is None:
            self._sender = self._heaviest_target_sender()
        sender = self._sender
        if self.algorithm.trigger_outcome(sender).fires_coin:
            self._sender = None  # this trigger sends the coin; pick a new sender afterwards
        return sender

    def _heaviest_target_sender(self) -> int:
        received = self.network.metrics.received
        best, best_key = self.n - 1, None
        for pid in range(self.n):
            outcome = self.algorithm.trigger_outcome(pid)
            if outcome.coin_target is None:
                continue
            key = (received[outcome.coin_target], -outcome.triggers_to_coin)
            if best_key is None or key > best_key:
                best, best_key = pid, key
        return best

    def _dodge(self) -> int:
        rounds = self.network.metrics.rounds
        if rounds != self._rounds_seen:  # counters reset at a round start: every processor is safe again
            self._rounds_seen = rounds
            self._free = deque(range(self.n))
        while self._free:
            pid = self._free.popleft()
            if not self.algorithm.trigger_outcome(pid).starts_collection:
                self._free.append(pid)
                return pid
            # This processor's next trigger would start a Collection; it stays blocked until the
            # round ends or the rule forces it.
        pid = self._forced % self.n  # every processor would start a Collection: the rule forces one
        self._forced += 1
        self._free.append(pid)
        return pid
