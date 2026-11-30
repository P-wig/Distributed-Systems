"""Turn result CSVs into summary tables, growth fits and figures.

Usage: python -m dtc.analysis comparison [growth ...] [--adversary uniform]
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

from dtc.analysis.derand import has_variants, make_derand_figures, ratio_table
from dtc.analysis.fits import fit_models
from dtc.analysis.highlights import make_highlights
from dtc.analysis.load import RESULTS_DIR, load_layers, load_results, resolve, summarize
from dtc.analysis.plots import (
    plot_layer_load,
    plot_metric_vs_n,
    plot_metric_vs_w,
    plot_normalized,
    plot_rounds_vs_w,
)

LOAD_METRICS = ["total_msgs", "max_rcv_load", "max_msg_load"]
NORMALIZING_MODELS = ["n log n log w", "n (log n + log w)"]
MODEL_SLUGS = {"n log n log w": "n_logn_logw", "n (log n + log w)": "n_logn_plus_logw"}


def make_report(
    names: list[str],
    results_dir: Path = RESULTS_DIR,
    figures_dir: Path = Path("figures"),
    adversary: str | None = None,
) -> dict:
    """Write `<tag>_summary.csv`, `<tag>_fits.csv` and figures; return what was produced.

    `adversary` restricts fits and plots to one trigger distribution. By default "uniform" is
    used when present, since pooling distributions would blur the comparison.
    """
    tag = "_".join(Path(n).stem for n in names)
    full = load_results(*names, results_dir=results_dir)
    derand = has_variants(full)
    df = full[full["variant"] == ""] if derand else full  # generic figures compare the random originals
    if adversary is None and "uniform" in set(full["adversary"]):
        adversary = "uniform"

    summary = summarize(full)
    summary_path = results_dir / f"{tag}_summary.csv"
    summary.to_csv(summary_path, index=False)

    fits = pd.concat([fit_models(full, m, adversary) for m in LOAD_METRICS], ignore_index=True)
    fits_path = results_dir / f"{tag}_fits.csv"
    fits.to_csv(fits_path, index=False)

    n_values = df[df["adversary"] == adversary]["n"] if adversary else df["n"]
    figures: list[Path] = []
    if n_values.nunique() >= 2:
        for metric in LOAD_METRICS:
            figures.append(plot_metric_vs_n(df, metric, figures_dir / f"{tag}_{metric}_vs_n.png", None, adversary))
        for model in NORMALIZING_MODELS:
            slug = MODEL_SLUGS[model]
            figures.append(plot_normalized(df, "total_msgs", model, figures_dir / f"{tag}_msgs_over_{slug}.png", None, adversary))
    selected = df if adversary is None else df[df["adversary"] == adversary]
    if selected.groupby("n")["w"].nunique().max() >= 2:
        for metric in LOAD_METRICS:
            figures.append(plot_metric_vs_w(df, metric, figures_dir / f"{tag}_{metric}_vs_w.png", adversary))
    if df["w"].nunique() >= 2:
        figures.append(plot_rounds_vs_w(df, figures_dir / f"{tag}_rounds_vs_w.png", adversary))
    figures += make_highlights(df, figures_dir, tag, adversary)

    layer_files = [resolve(n, results_dir, "_layers") for n in names]
    if all(p.exists() for p in layer_files):
        layers = load_layers(*names, results_dir=results_dir)
        layers = layers[layers["variant"] == ""] if derand else layers
        factors = set(layers["w_factor"])
        w_factor = "n_squared" if "n_squared" in factors else sorted(factors)[0]
        figures.append(plot_layer_load(layers, figures_dir / f"{tag}_layer_load.png", None, w_factor, adversary))

    ratios_path = None
    if derand:
        ratios_path = results_dir / f"{tag}_derand_ratios.csv"
        ratio_table(full).to_csv(ratios_path, index=False)
        figures += make_derand_figures(full, figures_dir, tag)

    return {
        "summary": summary_path, "fits": fits_path, "ratios": ratios_path, "figures": figures,
        "data": full, "fit_table": fits, "adversary": adversary,
    }  # fmt: skip


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m dtc.analysis", description=__doc__.splitlines()[0])
    parser.add_argument("results", nargs="+", help="config names or CSV paths (for example: comparison growth)")
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    parser.add_argument("--figures-dir", type=Path, default=Path("figures"))
    parser.add_argument("--adversary", default=None, help="restrict fits and plots to one adversary")
    args = parser.parse_args(argv)
    try:
        report = make_report(args.results, args.results_dir, args.figures_dir, args.adversary)
    except (FileNotFoundError, ValueError) as e:
        sys.exit(f"error: {e}")

    df = report["data"]
    print(f"adversary used for fits and plots: {report['adversary'] or 'all (pooled)'}")
    print(f"trials per algorithm: {df.groupby('algorithm').size().to_dict()}")
    failed = df[~df["alert_fired"]]
    if failed.empty:
        print("failures (no alert after w triggers): none")
    else:
        print("failures (no alert after w triggers), trials per algorithm/variant/adversary/n:")
        print(failed.groupby(["algorithm", "variant", "adversary", "n"]).size().to_string())
    best = report["fit_table"].query("best")[["algorithm", "variant", "metric", "model", "constant", "mean_rel_error", "points"]]
    print("\nbest-fitting growth model per algorithm, variant and metric:")
    print(best.to_string(index=False, float_format=lambda x: f"{x:.3g}"))
    print(f"\nwrote {report['summary']}\nwrote {report['fits']}")
    if report["ratios"]:
        print(f"wrote {report['ratios']}")
    print(f"wrote {len(report['figures'])} figures to {args.figures_dir}")
