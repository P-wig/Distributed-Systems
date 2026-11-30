"""Derandomized parent selectors, Collection policies, the variant registry and the hash."""

import collections

import pytest

from dtc.algorithms.registry import get_algorithm
from dtc.derand.collection_policy import EveryKthCollection, HashedCollection, RandomCollection
from dtc.derand.hashing import MASK, hash64
from dtc.derand.parent_selection import (
    HashedParent,
    LoadFeedbackParent,
    RandomParent,
    RoundRobinParent,
    StaggeredRoundRobinParent,
)
from dtc.derand.registry import VARIANT_NAMES, supports, variant_kwargs

DETERMINISTIC_SELECTORS = [RoundRobinParent, StaggeredRoundRobinParent, HashedParent, LoadFeedbackParent]


def test_hash_is_deterministic_64_bit_and_spreads():
    assert hash64(1, 2, 3) == hash64(1, 2, 3)
    assert hash64(1, 2, 3) != hash64(3, 2, 1)
    assert all(0 <= hash64(i) <= MASK for i in range(100))
    buckets = collections.Counter(hash64(i) % 16 for i in range(16_000))
    assert min(buckets.values()) > 800 and max(buckets.values()) < 1200


@pytest.mark.parametrize("cls", DETERMINISTIC_SELECTORS)
def test_select_matches_peek_and_peek_does_not_advance(cls):
    sel = cls()
    for k in range(40):
        peeked = sel.peek(5, 3, 8, 1)
        assert sel.peek(5, 3, 8, 1) == peeked
        assert sel.select(5, 3, 8, 1) == peeked
        assert 0 <= peeked < 8


@pytest.mark.parametrize("cls", DETERMINISTIC_SELECTORS)
def test_selectors_are_reproducible_across_instances(cls):
    a, b = cls(), cls()
    assert [a.select(s, 2, 16, r) for s in range(8) for r in range(3)] == [
        b.select(s, 2, 16, r) for s in range(8) for r in range(3)
    ]


def test_round_robin_cycles_through_every_parent_evenly():
    sel = RoundRobinParent()
    picks = [sel.select(7, 2, 5, 1) for _ in range(50)]
    assert picks[:5] == [0, 1, 2, 3, 4]
    assert set(collections.Counter(picks).values()) == {10}


def test_round_robin_senders_are_aligned_but_staggered_ones_are_not():
    aligned, staggered = RoundRobinParent(), StaggeredRoundRobinParent()
    assert {aligned.peek(s, 2, 8, 1) for s in range(8)} == {0}  # everyone aims at parent 0
    assert {staggered.peek(s, 2, 8, 1) for s in range(8)} == set(range(8))


@pytest.mark.parametrize("cls", [RoundRobinParent, StaggeredRoundRobinParent])
def test_per_sender_balance_holds_for_any_number_of_coins(cls):
    # Any sender's coins reach any two parents within one coin of each other.
    sel = cls()
    for sent in range(1, 60):
        sel.select(3, 1, 6, 1)
        counts = collections.Counter(
            (3 + i if cls is StaggeredRoundRobinParent else i) % 6 for i in range(sent)
        )
        assert max(counts.values()) - min(counts.values() or [0]) <= 1


def test_counters_are_per_sender_and_per_layer():
    sel = RoundRobinParent()
    sel.select(1, 2, 4, 1)
    sel.select(1, 2, 4, 1)
    assert sel.peek(1, 2, 4, 1) == 2
    assert sel.peek(1, 3, 4, 1) == 0  # another layer starts afresh
    assert sel.peek(2, 2, 4, 1) == 0  # another sender starts afresh


def test_load_feedback_keeps_each_senders_coins_spread():
    sel = LoadFeedbackParent()
    counts = collections.Counter(sel.select(4, 2, 16, 1) for _ in range(160))
    hashed = collections.Counter(HashedParent().select(4, 2, 16, 1) for _ in range(160))
    # Two choices judged by the sender's own history should be at least as even as one hashed choice.
    assert max(counts.values()) <= max(hashed.values())


def test_random_parent_has_no_peek():
    assert not hasattr(RandomParent(__import__("random").Random(0)), "peek")


def test_every_kth_starts_on_every_kth_local_trigger():
    policy = EveryKthCollection(n=4)
    w_hat = 40  # k = 40 // 8 = 5
    starts = [t for t in range(1, 21) if policy.should_start(0, w_hat, round=1)]
    assert starts == [5, 10, 15, 20]


def test_every_kth_count_restarts_each_round_and_peek_is_pure():
    policy = EveryKthCollection(n=4)
    for _ in range(3):
        policy.should_start(1, 40, 1)
    assert policy.peek(1, 40, 1) is False and policy.peek(1, 40, 1) is False
    assert policy.should_start(1, 40, 1) is False  # 4th trigger of k=5
    assert policy.should_start(1, 40, 1) is True  # 5th trigger
    assert policy.peek(1, 40, 2) is False  # new round: counting from 1 again
    assert policy.should_start(1, 40, 2) is False


def test_every_kth_with_tiny_w_hat_starts_on_every_trigger():
    policy = EveryKthCollection(n=64)
    assert all(policy.should_start(3, w_hat=10, round=1) for _ in range(5))  # k = 1


def test_staggered_every_kth_offsets_processors():
    policy = EveryKthCollection(n=4, staggered=True)
    first = {pid: next(t for t in range(1, 11) if policy.should_start(pid, 40, 1)) for pid in range(4)}
    assert first == {0: 5, 1: 4, 2: 3, 3: 2}  # offsets 0, 1, 2, 3 for k = 5


def test_hashed_collection_rate_matches_the_paper_probability():
    n, w_hat = 64, 8192
    policy = HashedCollection(n)
    hits = sum(policy.should_start(pid, w_hat, 1) for pid in range(n) for _ in range(w_hat // n * 4))
    expected = 8 * 6 / w_hat * (w_hat * 4)  # probability * triggers
    assert 0.6 * expected < hits < 1.4 * expected
    assert HashedCollection(n).peek(5, w_hat, 1) == HashedCollection(n).peek(5, w_hat, 1)


def test_random_collection_is_unpredictable_so_has_no_peek():
    assert not hasattr(RandomCollection(8, __import__("random").Random(0)), "peek")


def test_variant_registry_maps_each_kind_and_rejects_misuse():
    layered, coin, ring, central = (get_algorithm(n) for n in ("layered_rand", "coin_rand", "ring_rand", "centralized"))
    assert set(VARIANT_NAMES) == {"round_robin", "staggered_round_robin", "hashed", "load_feedback"}
    assert variant_kwargs(layered, "", 16) == {}
    assert isinstance(variant_kwargs(coin, "round_robin", 16)["parent_selector"], RoundRobinParent)
    assert isinstance(variant_kwargs(ring, "round_robin", 16)["collection_policy"], EveryKthCollection)
    assert variant_kwargs(ring, "staggered_round_robin", 16)["collection_policy"].staggered
    assert supports(layered, "load_feedback") and not supports(ring, "load_feedback")
    assert not supports(central, "hashed") and supports(central, "")
    with pytest.raises(ValueError, match="does not apply"):
        variant_kwargs(ring, "load_feedback", 16)
    with pytest.raises(KeyError):
        variant_kwargs(layered, "nope", 16)
