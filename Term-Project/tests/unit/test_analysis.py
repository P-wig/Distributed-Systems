"""Result loading, summaries, growth fits and figure generation."""

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from matplotlib.image import imread

from dtc.analysis.fits import fit_models
from dtc.analysis.highlights import _pick_n, make_highlights, plot_fit_quality
from dtc.analysis.load import infer_w_factor, layer_summary, load_layers, load_results, summarize
from dtc.analysis.plots import plot_metric_vs_n, plot_metric_vs_w
from dtc.analysis.report import make_report
from dtc.experiments.config import load_config
from dtc.experiments.run import run_experiment

POINTS = [(16, 256), (16, 1024), (64, 4096), (64, 24576), (256, 65536), (256, 524288), (1024, 1048576)]


def synthetic(model):
    rows = [
        {"algorithm": "synthetic", "variant": "", "n": n, "w": w, "adversary": "uniform", "seed": s,
         "alert_fired": True, "triggers_at_alert": w, "rounds": 1, "total_msgs": model(n, w),
         "max_rcv_load": 1, "max_msg_load": 1}
        for n, w in POINTS for s in range(2)
    ]  # fmt: skip
    df = pd.DataFrame(rows)
    df["w_factor"] = "other"
    return df


def test_fit_identifies_n_log_n_log_w():
    df = synthetic(lambda n, w: 3 * n * math.log2(n) * math.log2(w))
    fits = fit_models(df, "total_msgs")
    best = fits[fits["best"]].iloc[0]
    assert best["model"] == "n log n log w"
    assert best["constant"] == pytest.approx(3)
    assert best["mean_rel_error"] < 1e-9


def test_fit_identifies_n_times_log_n_plus_log_w():
    df = synthetic(lambda n, w: 2.5 * n * (math.log2(n) + math.log2(w)))
    best = fit_models(df, "total_msgs").query("best").iloc[0]
    assert best["model"] == "n (log n + log w)"
    assert best["constant"] == pytest.approx(2.5)


def test_infer_w_factor():
    assert infer_w_factor(16, 256) == "n_squared"
    assert infer_w_factor(16, 1024) == "n_squared_log_n"
    assert infer_w_factor(16, 4096) == "n_cubed"
    assert infer_w_factor(16, 77) == "other"


@pytest.fixture(scope="module")
def mini_results(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("mini")
    cfg_path = tmp / "mini.yaml"
    cfg_path.write_text(
        "name: mini\nalgorithms: [centralized, layered_rand, coin_rand, ring_rand]\n"
        "n: [8, 16, 32]\nw_factor: [n_squared, n_squared_log_n]\nadversaries: [uniform, few_nodes]\nseeds: 3\n",
        encoding="utf-8",
    )
    run_experiment(load_config(cfg_path), tmp, workers=1, progress=False)
    return tmp


def test_load_and_summarize(mini_results):
    df = load_results("mini", results_dir=mini_results)
    assert set(df["w_factor"]) == {"n_squared", "n_squared_log_n"}
    assert (df["variant"] == "").all()
    summary = summarize(df)
    assert len(summary) == 4 * 3 * 2 * 2  # algorithm x n x w x adversary
    assert (summary["runs"] == 3).all()
    assert (summary["failure_rate"] == 0).all()
    assert {"total_msgs_mean", "max_rcv_load_std", "rounds_max"} <= set(summary.columns)


def test_layer_summary_and_totals(mini_results):
    layers = load_layers("mini", results_dir=mini_results)
    df = load_results("mini", results_dir=mini_results)
    assert layers["sent"].sum() == df["total_msgs"].sum()
    mean = layer_summary(layers)
    assert {"layer", "received", "max_rcv_load"} <= set(mean.columns)


def test_report_writes_tables_and_figures(mini_results, tmp_path):
    figures = tmp_path / "figs"
    report = make_report(["mini"], results_dir=mini_results, figures_dir=figures)
    assert report["adversary"] == "uniform"
    assert report["summary"].exists() and report["fits"].exists()
    names = {p.name for p in report["figures"]}
    assert "mini_total_msgs_vs_n.png" in names
    assert "mini_max_rcv_load_vs_w.png" in names
    assert "mini_msgs_over_n_logn_logw.png" in names
    assert "mini_msgs_over_n_logn_plus_logw.png" in names
    assert "mini_rounds_vs_w.png" in names
    assert "mini_layer_load.png" in names
    for highlight in ("headline", "imbalance", "adversaries", "tradeoff", "fit_quality"):
        assert f"mini_highlight_{highlight}.png" in names
    for p in report["figures"]:
        assert p.read_bytes()[:4] == b"\x89PNG"


def test_highlights_skip_what_the_data_cannot_support(mini_results, tmp_path):
    df = load_results("mini", results_dir=mini_results)
    one_w = df[df["w_factor"] == "n_squared"]  # a single w per n: no growth-fit plot
    names = {p.name for p in make_highlights(one_w, tmp_path, "t")}
    assert "t_highlight_fit_quality.png" not in names
    assert "t_highlight_headline.png" in names
    one_adversary = df[df["adversary"] == "uniform"]
    names = {p.name for p in make_highlights(one_adversary, tmp_path, "t")}
    assert "t_highlight_adversaries.png" not in names and "t_highlight_tradeoff.png" not in names
    with pytest.raises(ValueError, match="several w values"):
        plot_fit_quality(one_w, tmp_path / "x.png")


def test_one_panel_per_w_rule_side_by_side(mini_results, tmp_path):
    df = load_results("mini", results_dir=mini_results)
    both = plot_metric_vs_n(df, "total_msgs", tmp_path / "both.png", None, "uniform")
    single = plot_metric_vs_n(df, "total_msgs", tmp_path / "single.png", "n_squared", "uniform")
    assert imread(both).shape[1] > 1.6 * imread(single).shape[1]  # two panels vs one


def test_metric_vs_w_needs_several_w_per_n(mini_results, tmp_path):
    df = load_results("mini", results_dir=mini_results)
    assert plot_metric_vs_w(df, "total_msgs", tmp_path / "w.png", "uniform").exists()
    with pytest.raises(ValueError, match="several w values"):
        plot_metric_vs_w(df[df["w_factor"] == "n_squared"], "total_msgs", tmp_path / "x.png")


def test_adversary_charts_use_the_n_with_every_adversary(mini_results):
    df = load_results("mini", results_dir=mini_results)
    partial = df[~((df["n"] == 32) & (df["adversary"] == "few_nodes"))]
    assert _pick_n(partial) == 16


def test_fits_on_real_data_flag_one_best_model_per_group(mini_results):
    df = load_results("mini", results_dir=mini_results)
    fits = fit_models(df, "total_msgs")
    assert (fits.groupby("algorithm")["best"].sum() == 1).all()
    assert np.isfinite(fits["constant"]).all()
