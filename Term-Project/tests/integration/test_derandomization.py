"""Derandomized variants: what stays correct, and what the experiments showed breaks."""

import statistics

import pytest

from dtc.adversary import ADVERSARIES, make_adversary
from dtc.algorithms.registry import get_algorithm
from dtc.core.metrics import Metrics
from dtc.core.network import Network
from dtc.core.rng import make_rng
from dtc.derand.registry import variant_kwargs
from dtc.experiments.config import TrialSpec
from dtc.experiments.run import run_trial

TREE_VARIANTS = ["round_robin", "staggered_round_robin", "hashed", "load_feedback"]
EVERY_KTH_VARIANTS = ["round_robin", "staggered_round_robin"]
ALL_ADVERSARIES = sorted(ADVERSARIES)


def mean(algorithm, variant, n, adversary, metric, seeds=3, w=None):
    w = w or n * n
    return statistics.mean(
        getattr(run_trial(TrialSpec(algorithm, n, w, adversary, s, variant)), metric) for s in range(seeds)
    )


@pytest.mark.parametrize("algorithm", ["layered_rand", "coin_rand"])
@pytest.mark.parametrize("variant", TREE_VARIANTS)
@pytest.mark.parametrize("adversary", ALL_ADVERSARIES)
@pytest.mark.parametrize("n", [8, 16, 33])
def test_tree_variants_stay_exact_against_every_adversary(algorithm, variant, adversary, n):
    # Parent choice never affects counting, only where the load lands.
    for w in (1, n, n * n):
        r = run_trial(TrialSpec(algorithm, n, w, adversary, 0, variant))
        assert r.alert_fired and r.triggers_at_alert == w


@pytest.mark.parametrize("variant", EVERY_KTH_VARIANTS)
@pytest.mark.parametrize("adversary", ALL_ADVERSARIES)
@pytest.mark.parametrize("n", [8, 16, 33, 64])
def test_every_kth_collection_is_exact_even_against_the_adaptive_adversary(variant, adversary, n):
    # k = w_hat / 2n guarantees (by pigeonhole) that a Collection fires in time, whatever the pattern.
    for w in (1, n, 5 * n, n * n):
        r = run_trial(TrialSpec("ring_rand", n, w, adversary, 0, variant))
        assert r.alert_fired and r.triggers_at_alert == w


@pytest.mark.parametrize("n", [64, 128])
def test_hashed_collection_fails_against_the_adaptive_adversary(n):
    # The adversary can compute the hash, so it always feeds a processor that will not start a
    # Collection: no Collection ever runs and the alert never fires.
    r = run_trial(TrialSpec("ring_rand", n, n * n, "adaptive", 0, "hashed"))
    assert not r.alert_fired
    assert r.total_msgs == 0


def test_hashed_collection_works_against_oblivious_adversaries():
    for adversary in ("uniform", "single_node", "few_nodes"):
        assert run_trial(TrialSpec("ring_rand", 64, 4096, adversary, 0, "hashed")).alert_fired


def test_randomized_ring_survives_the_adaptive_adversary():
    # The adversary cannot predict the paper's random choice, so it plays an oblivious strategy.
    results = [run_trial(TrialSpec("ring_rand", 64, 4096, "adaptive", s)) for s in range(20)]
    assert all(r.alert_fired for r in results)


def test_every_kth_collection_costs_more_messages_and_the_gap_grows_with_n():
    ratios = []
    for n in (64, 256):
        random_msgs = mean("ring_rand", "", n, "uniform", "total_msgs")
        kth_msgs = mean("ring_rand", "round_robin", n, "uniform", "total_msgs")
        ratios.append(kth_msgs / random_msgs)
    assert ratios[0] > 1.5
    assert ratios[1] > 3 and ratios[1] > 1.5 * ratios[0]


def test_aligned_round_robin_overloads_coinrand_even_for_uniform_triggers():
    random_load = mean("coin_rand", "", 256, "uniform", "max_rcv_load")
    aligned = mean("coin_rand", "round_robin", 256, "uniform", "max_rcv_load")
    staggered = mean("coin_rand", "staggered_round_robin", 256, "uniform", "max_rcv_load")
    assert aligned > 2 * random_load  # every sender's k-th coin goes to the same parent
    assert staggered < 1.3 * random_load  # staggering removes the alignment


def test_adaptive_adversary_beats_staggered_round_robin_on_coinrand():
    oblivious = mean("coin_rand", "staggered_round_robin", 64, "uniform", "max_rcv_load", seeds=1)
    adaptive = mean("coin_rand", "staggered_round_robin", 64, "adaptive", "max_rcv_load", seeds=1)
    assert adaptive > 1.5 * oblivious


def test_adaptive_adversary_is_deterministic_against_deterministic_variants():
    a = run_trial(TrialSpec("coin_rand", 32, 1024, "adaptive", 0, "hashed"))
    b = run_trial(TrialSpec("coin_rand", 32, 1024, "adaptive", 7, "hashed"))
    assert (a.max_rcv_load, a.total_msgs, a.rounds) == (b.max_rcv_load, b.total_msgs, b.rounds)


def build(algorithm_name, variant, n=16):
    cls = get_algorithm(algorithm_name)
    network = Network(n, Metrics(n))
    algorithm = cls(n, n * n, make_rng(0, "algorithm"), **variant_kwargs(cls, variant, n))
    algorithm.setup(network)
    adversary = make_adversary("adaptive", n, n * n, make_rng(0, "adversary"))
    adversary.bind(network, algorithm)
    return algorithm, network, adversary


@pytest.mark.parametrize(
    "algorithm, variant, mode",
    [
        ("layered_rand", "round_robin", "herd"),
        ("coin_rand", "hashed", "herd"),
        ("ring_rand", "hashed", "dodge"),
        ("ring_rand", "staggered_round_robin", "dodge"),
        ("layered_rand", "", "fallback"),
        ("coin_rand", "", "fallback"),
        ("ring_rand", "", "fallback"),
        ("centralized", "", "fallback"),
    ],
)
def test_adaptive_adversary_picks_a_strategy_from_what_is_predictable(algorithm, variant, mode):
    assert build(algorithm, variant)[2].mode == mode


def test_trigger_outcome_reports_the_next_coin():
    algorithm, network, _ = build("coin_rand", "round_robin", n=16)
    outcome = algorithm.trigger_outcome(3)
    p = network.processors[3]
    assert outcome.triggers_to_coin == p.tau - p.c and not outcome.fires_coin
    for _ in range(p.tau - 1):
        p.on_trigger()
    assert algorithm.trigger_outcome(3).fires_coin
    before = algorithm.trigger_outcome(3).coin_target
    assert algorithm.trigger_outcome(3).coin_target == before  # peeking does not advance the rule
    assert algorithm.trigger_outcome(0).coin_target == algorithm.trigger_outcome(5).coin_target  # aligned


def test_random_algorithms_expose_no_prediction():
    algorithm, _, _ = build("layered_rand", "")
    assert algorithm.trigger_outcome(5).coin_target is None
    algorithm, _, _ = build("ring_rand", "")
    assert algorithm.trigger_outcome(5).starts_collection is None
