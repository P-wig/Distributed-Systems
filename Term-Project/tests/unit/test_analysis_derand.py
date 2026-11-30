"""Derandomization analysis: ratios to the random original, figures and report wiring."""

import pytest

from dtc.analysis.derand import has_variants, make_derand_figures, plot_gap_vs_n, ratio_table
from dtc.analysis.load import load_results
from dtc.analysis.report import make_report
from dtc.experiments.config import load_config
from dtc.experiments.run import run_experiment


@pytest.fixture(scope="module")
def derand_results(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("derand")
    cfg = tmp / "dmini.yaml"
    cfg.write_text(
        "name: dmini\nalgorithms: [layered_rand, coin_rand, ring_rand]\n"
        'variants: ["", round_robin, hashed]\nn: [32, 64]\nw_factor: n_squared\n'
        "adversaries: [uniform, adaptive]\nseeds: 2\n",
        encoding="utf-8",
    )
    run_experiment(load_config(cfg), tmp, workers=1, progress=False)
    return tmp


def test_ratio_table_compares_each_variant_to_the_random_original(derand_results):
    df = load_results("dmini", results_dir=derand_results)
    assert has_variants(df)
    table = ratio_table(df)
    random_rows = table[table["variant"] == ""]
    assert (random_rows["total_msgs_vs_random"] == 1).all()
    row = table.query("algorithm == 'coin_rand' and variant == 'round_robin' and n == 64 and adversary == 'uniform'").iloc[0]
    base = table.query("algorithm == 'coin_rand' and variant == '' and n == 64 and adversary == 'uniform'").iloc[0]
    assert row["max_rcv_load_vs_random"] == pytest.approx(row["max_rcv_load"] / base["max_rcv_load"])
    assert row["max_rcv_load_vs_random"] > 1  # aligned round robin is worse than random


def test_ratio_table_records_failures(derand_results):
    table = ratio_table(load_results("dmini", results_dir=derand_results))
    hashed = table.query("algorithm == 'ring_rand' and variant == 'hashed' and n == 64")
    assert hashed.set_index("adversary").loc["adaptive", "failure_rate"] == 1.0
    assert hashed.set_index("adversary").loc["uniform", "failure_rate"] == 0.0
    assert (table.query("variant == '' or variant == 'round_robin'")["failure_rate"] == 0).all()


def test_report_writes_derandomization_outputs(derand_results, tmp_path):
    report = make_report(["dmini"], results_dir=derand_results, figures_dir=tmp_path / "figs")
    names = {p.name for p in report["figures"]}
    assert {"dmini_derand_tree.png", "dmini_derand_ring.png", "dmini_derand_gap_vs_n.png"} <= names
    assert report["ratios"].exists()
    for p in report["figures"]:
        assert p.read_bytes()[:4] == b"\x89PNG"


def test_gap_chart_needs_several_n(derand_results, tmp_path):
    df = load_results("dmini", results_dir=derand_results)
    one_n = df[df["n"] == 32]
    with pytest.raises(ValueError, match="several n"):
        plot_gap_vs_n(one_n, tmp_path / "x.png")
    names = {p.name for p in make_derand_figures(one_n, tmp_path, "t")}
    assert "t_derand_gap_vs_n.png" not in names and "t_derand_tree.png" in names
