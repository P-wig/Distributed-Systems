import pytest

from dtc.experiments.config import TrialSpec
from dtc.experiments.live import LiveTrial
from dtc.experiments.run import run_trial


def spec(algorithm="coin_rand", adversary="uniform", n=16, w=256, seed=1, variant=""):
    return TrialSpec(algorithm=algorithm, n=n, w=w, adversary=adversary, seed=seed, variant=variant)


@pytest.mark.parametrize("algorithm", ["centralized", "layered_rand", "coin_rand", "ring_rand"])
def test_stepping_matches_a_full_run(algorithm):
    trial = LiveTrial(spec(algorithm))
    while not trial.finished:
        trial.advance(7)
    expected = run_trial(spec(algorithm))
    assert trial.alert_fired == expected.alert_fired
    assert trial.delivered == expected.triggers_at_alert
    assert trial.metrics.total_msgs == expected.total_msgs
    assert trial.metrics.max_rcv_load == expected.max_rcv_load


def test_alert_fires_at_exactly_w_and_stops_delivering():
    trial = LiveTrial(spec("layered_rand"))
    assert trial.status == "running"
    trial.advance(10_000)
    assert trial.status == "alert"
    assert trial.delivered == 256
    assert trial.advance(10) == 0


def test_time_budget_returns_early():
    trial = LiveTrial(spec(n=64, w=4096))
    delivered = trial.advance(4096, seconds=0.0)
    assert 0 < delivered < 4096
    assert not trial.finished


def test_switching_adversary_keeps_state_and_still_alerts_at_w():
    trial = LiveTrial(spec("coin_rand", "uniform"))
    trial.advance(100)
    before = trial.metrics.total_msgs
    trial.switch_adversary("single_node")
    assert trial.adversary_name == "single_node"
    assert trial.adversary_history == [(0, "uniform"), (100, "single_node")]
    assert trial.metrics.total_msgs == before
    trial.advance(10_000)
    assert trial.status == "alert"
    assert trial.delivered == 256


def test_switching_to_the_current_adversary_is_a_no_op():
    trial = LiveTrial(spec())
    trial.switch_adversary("uniform")
    assert trial.adversary_history == [(0, "uniform")]


def test_switch_to_adaptive_works_for_a_deterministic_variant():
    trial = LiveTrial(spec("coin_rand", "uniform", variant="round_robin"))
    trial.advance(50)
    trial.switch_adversary("adaptive")
    trial.advance(10_000)
    assert trial.status == "alert"
    assert trial.delivered == 256
