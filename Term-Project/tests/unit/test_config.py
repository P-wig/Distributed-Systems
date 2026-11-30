"""Experiment config loading and trial expansion tests."""

from pathlib import Path

import pytest

from dtc.experiments.config import compute_w, expand_trials, load_config

CONFIGS = Path(__file__).resolve().parents[2] / "configs"


def test_compute_w():
    assert compute_w(16, "n_squared") == 256
    assert compute_w(16, "n_squared_log_n") == 256 * 4
    assert compute_w(16, "n_cubed") == 4096
    with pytest.raises(ValueError):
        compute_w(16, "bogus")


def test_smoke_config_expands_to_all_trials():
    cfg = load_config(CONFIGS / "smoke.yaml")
    trials = expand_trials(cfg)
    assert len(trials) == 4 * 1 * 1 * 3  # algorithms x n x adversaries x seeds
    assert {t.w for t in trials} == {15**2}
    assert sorted({t.seed for t in trials}) == [0, 1, 2]
    assert all(t.variant == "" for t in trials)


def test_derandomization_config_includes_variants_and_skips_inapplicable_ones():
    cfg = load_config(CONFIGS / "derandomization.yaml")
    trials = expand_trials(cfg)
    assert cfg.variants[0] == ""  # the randomized original is the baseline
    per_algorithm = {a: {t.variant for t in trials if t.algorithm == a} for a in cfg.algorithms}
    assert per_algorithm["layered_rand"] == per_algorithm["coin_rand"] == set(cfg.variants)
    assert per_algorithm["ring_rand"] == set(cfg.variants) - {"load_feedback"}
    assert len(trials) == (5 + 5 + 4) * 3 * len(cfg.adversaries) * 30
    assert "adaptive" in cfg.adversaries


def test_unknown_variant_is_rejected(tmp_path):
    path = tmp_path / "v.yaml"
    path.write_text(
        "name: v\nalgorithms: [layered_rand]\nvariants: [nope]\nn: [8]\nw_factor: n_squared\nadversaries: [uniform]\nseeds: 1\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="nope"):
        load_config(path)


def test_w_factor_list_expands_per_factor():
    cfg = load_config(CONFIGS / "growth.yaml")
    assert cfg.w_factors == ["n_squared", "n_squared_log_n", "n_cubed"]
    ws = {(t.n, t.w) for t in expand_trials(cfg)}
    assert (16, 256) in ws and (16, 1024) in ws and (256, 256**3) in ws
    assert len(ws) == 3 * 3


def test_n_cubed_is_rejected_for_large_n(tmp_path):
    path = tmp_path / "big.yaml"
    path.write_text(
        "name: big\nalgorithms: [centralized]\nn: [512]\nw_factor: n_cubed\nadversaries: [uniform]\nseeds: 1\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="n_cubed"):
        load_config(path)


@pytest.mark.parametrize("name", ["smoke", "comparison", "derandomization", "growth", "scaling"])
def test_all_shipped_configs_load(name):
    assert expand_trials(load_config(CONFIGS / f"{name}.yaml"))
