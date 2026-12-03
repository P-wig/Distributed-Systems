"""Presentation figures that highlight the main findings of the experiments.

Each function takes a results DataFrame from `dtc.analysis.load` and writes one PNG:

- `plot_headline`: total messages, MaxRcvLoad and MaxMsgLoad against n in one view.
- `plot_adversary_robustness`: MaxRcvLoad and MaxMsgLoad per adversary at one n.
- `plot_tradeoff`: total messages against MaxRcvLoad, the cost of balancing load.
- `plot_imbalance`: busiest processor's receive load relative to a perfectly even spread.
- `plot_fit_quality`: measured total messages against each algorithm's best growth model.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import NullFormatter

from dtc.analysis.fits import MODELS, fit_models
from dtc.analysis.plots import COLORS, METRIC_LABELS, _save, _select

ADVERSARY_ORDER = ["uniform", "permutation", "bursty", "few_nodes", "single_node"]
ALGORITHM_ORDER = ["centralized", "layered_rand", "coin_rand", "ring_rand"]


def _short(value: float) -> str:
    if value >= 1e6:
        return f"{value / 1e6:.1f}M"
    if value >= 1e3:
        return f"{value / 1e3:.1f}k" if value < 1e4 else f"{value / 1e3:.0f}k"
    return f"{value:.0f}"


def _algorithms(df: pd.DataFrame) -> list[str]:
    present = set(df["algorithm"])
    return [a for a in ALGORITHM_ORDER if a in present] + sorted(present - set(ALGORITHM_ORDER))


def _pick_n(df: pd.DataFrame) -> int:
    """Largest n that has the most adversaries, so the adversary comparison is complete."""
    counts = df.groupby("n")["adversary"].nunique()
    return int(counts[counts == counts.max()].index.max())


def plot_headline(df: pd.DataFrame, path: str | Path, w_factor: str | None = "n_squared", adversary: str | None = "uniform") -> Path:
    """Three panels (messages, MaxRcvLoad, MaxMsgLoad) against n, one line per algorithm."""
    data = _select(df, w_factor, adversary)
    metrics = ["total_msgs", "max_rcv_load", "max_msg_load"]
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    for ax, metric in zip(axes, metrics):
        grouped = data.groupby(["algorithm", "n"])[metric].agg(["mean", "std"]).reset_index()
        for algorithm in _algorithms(grouped):
            g = grouped[grouped["algorithm"] == algorithm]
            ax.errorbar(g["n"], g["mean"], yerr=g["std"].fillna(0), marker="o", capsize=3, color=COLORS.get(algorithm), label=algorithm)
        ax.set_xscale("log", base=2)
        ax.set_yscale("log")
        ax.set_xlabel("n (processors)")
        ax.set_title(METRIC_LABELS[metric])
        ax.grid(True, which="both", alpha=0.3)
    axes[0].legend()
    details = ", ".join(x for x in (f"w = {w_factor}" if w_factor else None, f"{adversary} triggers" if adversary else None) if x)
    fig.suptitle(f"Cost and load as the system grows ({details})", fontsize=13)
    return _save(fig, path)


def plot_adversary_robustness(df: pd.DataFrame, path: str | Path, n: int | None = None, w_factor: str | None = "n_squared") -> Path:
    """Grouped bars of MaxRcvLoad and MaxMsgLoad per adversary at one n (log scale)."""
    data = _select(df, w_factor, None)
    n = n or _pick_n(data)
    data = data[data["n"] == n]
    adversaries = [a for a in ADVERSARY_ORDER if a in set(data["adversary"])] + sorted(set(data["adversary"]) - set(ADVERSARY_ORDER))
    algorithms = _algorithms(data)
    width = 0.8 / len(algorithms)
    fig, axes = plt.subplots(1, 2, figsize=(15, 4.8))
    for ax, metric in zip(axes, ["max_rcv_load", "max_msg_load"]):
        means = data.groupby(["adversary", "algorithm"])[metric].mean()
        for i, algorithm in enumerate(algorithms):
            values = [means.get((adv, algorithm), np.nan) for adv in adversaries]
            bars = ax.bar(np.arange(len(adversaries)) + (i - (len(algorithms) - 1) / 2) * width, values, width, color=COLORS.get(algorithm), label=algorithm)
            ax.bar_label(bars, labels=[_short(v) for v in values], fontsize=6, rotation=90, padding=2)
        ax.set_xticks(np.arange(len(adversaries)), adversaries)
        ax.set_yscale("log")
        ax.set_ylim(top=ax.get_ylim()[1] * 2.5)
        ax.set_title(METRIC_LABELS[metric])
        ax.grid(True, axis="y", which="both", alpha=0.3)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=len(algorithms), fontsize=10, bbox_to_anchor=(0.5, -0.03))
    fig.subplots_adjust(bottom=0.18)
    axes[0].set_ylabel("busiest processor (mean over seeds)")
    fig.suptitle(f"Effect of the trigger pattern at n = {n}, w = {w_factor}", fontsize=13)
    return _save(fig, path)


def plot_tradeoff(df: pd.DataFrame, path: str | Path, n: int | None = None, w_factor: str | None = "n_squared") -> Path:
    """Total messages against MaxRcvLoad: one point per algorithm, bars span the adversaries."""
    data = _select(df, w_factor, None)
    n = n or _pick_n(data)
    data = data[data["n"] == n]
    per_adversary = data.groupby(["algorithm", "adversary"])[["total_msgs", "max_rcv_load"]].mean().reset_index()
    fig, ax = plt.subplots(figsize=(7.5, 5.5))
    for algorithm in _algorithms(per_adversary):
        g = per_adversary[per_adversary["algorithm"] == algorithm]
        x, y = g["total_msgs"], g["max_rcv_load"]
        ax.errorbar(x.mean(), y.mean(), xerr=[[x.mean() - x.min()], [x.max() - x.mean()]], yerr=[[y.mean() - y.min()], [y.max() - y.mean()]],
                    fmt="o", markersize=11, capsize=4, color=COLORS.get(algorithm), markeredgecolor="black", elinewidth=1.5)
        ax.annotate(algorithm, (x.mean(), y.mean()), textcoords="offset points", xytext=(10, 10), fontsize=10, color=COLORS.get(algorithm), fontweight="bold")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("total messages (lower is cheaper)")
    ax.set_ylabel("MaxRcvLoad (lower is more balanced)")
    patterns = per_adversary["adversary"].nunique()
    ax.set_title(f"Cost vs balance at n = {n}, w = {w_factor}\n(bars span the {patterns} trigger patterns)")
    ax.grid(True, which="both", alpha=0.3)
    ax.annotate("ideal: cheap and balanced", xy=(0.03, 0.04), xycoords="axes fraction", fontsize=9, style="italic")
    return _save(fig, path)


def plot_imbalance(df: pd.DataFrame, path: str | Path, w_factor: str | None = "n_squared", adversary: str | None = "uniform") -> Path:
    """MaxRcvLoad divided by the average receive load per processor (1 = perfectly even)."""
    data = _select(df, w_factor, adversary).copy()
    data["imbalance"] = data["max_rcv_load"] / (data["total_msgs"] / data["n"])
    grouped = data.groupby(["algorithm", "n"])["imbalance"].agg(["mean", "std"]).reset_index()
    fig, ax = plt.subplots(figsize=(7.5, 5))
    for algorithm in _algorithms(grouped):
        g = grouped[grouped["algorithm"] == algorithm]
        ax.errorbar(g["n"], g["mean"], yerr=g["std"].fillna(0), marker="o", capsize=3, color=COLORS.get(algorithm), label=algorithm)
    ax.axhline(1, color="black", linestyle="--", linewidth=1, label="perfectly even")
    ax.set_xscale("log", base=2)
    ax.set_yscale("log")
    ax.set_xlabel("n (processors)")
    ax.set_ylabel("MaxRcvLoad / average receive load")
    ax.set_title("How uneven is the load? (lower is better)")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_fit_quality(df: pd.DataFrame, path: str | Path, adversary: str | None = "uniform") -> Path:
    """Measured total messages against each algorithm's best-fitting growth model."""
    data = _select(df, None, adversary)
    fits = fit_models(data, "total_msgs")
    best = fits[fits["best"]]
    algorithms = _algorithms(best)
    if data.groupby("n")["w"].nunique().max() < 2:
        raise ValueError("fit-quality plot needs several w values per n (see configs/growth.yaml)")
    fig, axes = plt.subplots(1, len(algorithms), figsize=(4.2 * len(algorithms), 4.2))
    axes = np.atleast_1d(axes)
    for ax, algorithm in zip(axes, algorithms):
        row = best[best["algorithm"] == algorithm].iloc[0]
        points = data[data["algorithm"] == algorithm].groupby(["n", "w"], as_index=False)["total_msgs"].mean()
        f = MODELS["total_msgs"][row["model"]](points["n"].to_numpy(float), points["w"].to_numpy(float))
        order = np.argsort(f)
        ax.scatter(f, points["total_msgs"], color=COLORS.get(algorithm), s=40, zorder=3, label="measured")
        ax.plot(f[order], row["constant"] * f[order], "k--", linewidth=1, label=f"{row['constant']:.2f} x model")
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.yaxis.set_minor_formatter(NullFormatter())
        ax.set_xlabel(row["model"])
        ax.set_title(f"{algorithm}\nmean error {row['mean_rel_error']:.1%}", fontsize=10)
        ax.grid(True, which="both", alpha=0.3)
        ax.legend(fontsize=8)
    axes[0].set_ylabel("total messages")
    fig.suptitle("Measured message complexity vs best-fitting growth formula", fontsize=13, y=1.04)
    return _save(fig, path)


def make_highlights(df: pd.DataFrame, figures_dir: Path, tag: str, adversary: str | None = "uniform") -> list[Path]:
    """Write every highlight figure the data supports; return the paths."""
    figures_dir = Path(figures_dir)
    paths: list[Path] = []
    if df["n"].nunique() >= 2:
        paths.append(plot_headline(df, figures_dir / f"{tag}_highlight_headline.png", adversary=adversary))
        paths.append(plot_imbalance(df, figures_dir / f"{tag}_highlight_imbalance.png", adversary=adversary))
    if df["adversary"].nunique() >= 2:
        paths.append(plot_adversary_robustness(df, figures_dir / f"{tag}_highlight_adversaries.png"))
        paths.append(plot_tradeoff(df, figures_dir / f"{tag}_highlight_tradeoff.png"))
    if df.groupby("n")["w"].nunique().max() >= 2:
        paths.append(plot_fit_quality(df, figures_dir / f"{tag}_highlight_fit_quality.png", adversary=adversary))
    return paths
