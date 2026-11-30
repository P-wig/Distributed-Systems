"""What the next trigger at a processor would do, as visible to an adaptive adversary."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TriggerOutcome:
    """The adversary knows the algorithm, including any deterministic rule it uses.

    Fields are None when the quantity is not predictable (for example a random choice).
    """

    fires_coin: bool = False  # the next trigger makes this processor send a coin
    triggers_to_coin: int | None = None  # triggers still needed before its next coin
    coin_target: int | None = None  # processor that would receive that coin
    starts_collection: bool | None = None  # the next trigger starts a Collection
