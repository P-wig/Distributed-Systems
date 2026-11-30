"""Name -> derandomized variant lookup, and which algorithms each variant applies to.

Each algorithm has one random choice (`Algorithm.randomness`): "parent" for LayeredRand and
CoinRand (which processor receives a coin) and "collection" for RingRand (when to start a
Collection). A variant name replaces that choice, so one name can map to a different rule per
kind: `round_robin` is round-robin parent selection for the tree algorithms and an
every-k-th-trigger Collection rule for RingRand.
"""

from dtc.derand.collection_policy import EveryKthCollection, HashedCollection
from dtc.derand.parent_selection import (
    HashedParent,
    LoadFeedbackParent,
    RoundRobinParent,
    StaggeredRoundRobinParent,
)

PARENT_VARIANTS = {
    "round_robin": lambda n: RoundRobinParent(),
    "staggered_round_robin": lambda n: StaggeredRoundRobinParent(),
    "hashed": lambda n: HashedParent(),
    "load_feedback": lambda n: LoadFeedbackParent(),
}
COLLECTION_VARIANTS = {
    "round_robin": lambda n: EveryKthCollection(n),
    "staggered_round_robin": lambda n: EveryKthCollection(n, staggered=True),
    "hashed": lambda n: HashedCollection(n),
}
VARIANT_NAMES = sorted(set(PARENT_VARIANTS) | set(COLLECTION_VARIANTS))


def _table(randomness: str | None) -> dict:
    return {"parent": PARENT_VARIANTS, "collection": COLLECTION_VARIANTS}.get(randomness, {})


def supports(algorithm_cls, variant: str) -> bool:
    """Whether `variant` replaces a random choice of `algorithm_cls` ("" is the original)."""
    return not variant or variant in _table(algorithm_cls.randomness)


def variant_kwargs(algorithm_cls, variant: str, n: int) -> dict:
    """Constructor keyword arguments that install `variant` into an algorithm (empty for the original)."""
    if not variant:
        return {}
    if variant not in VARIANT_NAMES:
        raise KeyError(f"unknown variant {variant!r}; available: {VARIANT_NAMES}")
    if not supports(algorithm_cls, variant):
        raise ValueError(f"variant {variant!r} does not apply to {algorithm_cls.name}")
    key = "parent_selector" if algorithm_cls.randomness == "parent" else "collection_policy"
    return {key: _table(algorithm_cls.randomness)[variant](n)}
