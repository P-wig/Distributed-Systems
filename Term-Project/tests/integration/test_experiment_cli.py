"""Experiment runner: CSV output, parallel/serial equivalence, per-layer load and fail-fast checks."""

from pathlib import Path

import pandas as pd
import pytest

from dtc.experiments.config import expand_trials, load_config
from dtc.experiments.run import main, run_experiment, run_trial_detailed
from dtc.experiments.config import TrialSpec

CONFIGS = Path(__file__).resolve().parents[2] / "configs"
RESULT_COLUMNS = [
    "algorithm", "variant", "n", "w", "adversary", "seed", "alert_fired",
    "triggers_at_alert", "rounds", "total_msgs", "max_rcv_load", "max_msg_load",
]  # fmt: skip


def write_config(tmp_path, **overrides):
    values = {
        "name": "mini",
        "algorithms": "[centralized, layered_rand, coin_rand, ring_rand]",
        "n": "[8, 16]",
        "w_factor": "n_squared",
        "adversaries": "[uniform, few_nodes]",
        "seeds": 2,
    } | overrides
    path = tmp_path / f"{values['name']}.yaml"
    path.write_text("\n".join(f"{k}: {v}" for k, v in values.items()), encoding="utf-8")
    return path


def test_cli_writes_results_and_layer_csvs(tmp_path):
    out = tmp_path / "out"
    main([str(CONFIGS / "smoke.yaml"), "--workers", "1", "--out-dir", str(out)])
    results = pd.read_csv(out / "smoke.csv")
    assert list(results.columns) == RESULT_COLUMNS
    assert len(results) == len(expand_trials(load_config(CONFIGS / "smoke.yaml")))
    assert results["alert_fired"].all()
    assert (results["triggers_at_alert"] == results["w"]).all()
    assert (out / "smoke_layers.csv").exists()


def test_parallel_output_is_identical_to_serial(tmp_path):
    cfg = load_config(write_config(tmp_path))
    serial = run_experiment(cfg, tmp_path / "serial", workers=1, progress=False)
    parallel = run_experiment(cfg, tmp_path / "parallel", workers=3, progress=False)
    for a, b in zip(serial, parallel):
        assert a.read_bytes() == b.read_bytes()


@pytest.mark.parametrize("algorithm", ["centralized", "layered_rand", "coin_rand", "ring_rand"])
@pytest.mark.parametrize("n", [8, 15, 16])
def test_layer_loads_add_up_to_totals(algorithm, n):
    trial, layers = run_trial_detailed(TrialSpec(algorithm, n, n * n, "uniform", 0))
    assert sum(layer.sent for layer in layers) == trial.total_msgs
    assert sum(layer.received for layer in layers) == trial.total_msgs
    assert sum(layer.processors for layer in layers) == n
    assert max(layer.max_rcv_load for layer in layers) == trial.max_rcv_load
    assert max(layer.max_msg_load for layer in layers) == trial.max_msg_load


def test_layer_structure_per_algorithm():
    layers = {
        a: [layer.layer for layer in run_trial_detailed(TrialSpec(a, 15, 225, "uniform", 0))[1]]
        for a in ("centralized", "layered_rand", "coin_rand", "ring_rand")
    }
    assert layers["centralized"] == [0, 1]  # master, workers
    assert layers["layered_rand"] == [0, 1, 2, 3]
    assert layers["coin_rand"] == [0, 1, 2, 3]
    assert layers["ring_rand"] == [0]


def test_root_layer_is_the_hotspot_for_centralized():
    _, layers = run_trial_detailed(TrialSpec("centralized", 16, 256, "uniform", 0))
    master, workers = layers
    assert master.max_rcv_load > 5 * workers.max_rcv_load


def test_unknown_names_fail_before_running(tmp_path):
    bad_adversary = write_config(tmp_path, name="badadv", adversaries="[nope]")
    with pytest.raises(SystemExit) as e:
        main([str(bad_adversary), "--out-dir", str(tmp_path)])
    assert "nope" in str(e.value)
    bad = write_config(tmp_path, name="bad", algorithms="[nope]")
    with pytest.raises(SystemExit):
        main([str(bad), "--out-dir", str(tmp_path)])
    assert not list(tmp_path.glob("*.csv"))


def test_variants_run_and_are_recorded(tmp_path):
    cfg = write_config(
        tmp_path, name="var", algorithms="[layered_rand, ring_rand]", variants='["", hashed, load_feedback]',
        n="[16]", adversaries="[uniform, adaptive]", seeds=1,
    )
    main([str(cfg), "--workers", "1", "--out-dir", str(tmp_path)])
    results = pd.read_csv(tmp_path / "var.csv", keep_default_na=False)
    pairs = set(zip(results["algorithm"], results["variant"]))
    # load_feedback replaces a parent choice only, so RingRand skips it; "" is the original.
    assert pairs == {("layered_rand", ""), ("layered_rand", "hashed"), ("layered_rand", "load_feedback"),
                     ("ring_rand", ""), ("ring_rand", "hashed")}
    assert (results["adversary"].unique() == ["uniform", "adaptive"]).all()


def test_unknown_variant_is_rejected_when_loading(tmp_path):
    cfg = write_config(tmp_path, name="badvar", variants="[nope]")
    with pytest.raises(SystemExit) as e:
        main([str(cfg), "--out-dir", str(tmp_path)])
    assert "nope" in str(e.value)
