"""Figures for the report: message growth, load comparison, per-layer load, rounds."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # file output only; keeps this importable on machines without a display
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from dtc.analysis.fits import MODELS

COLORS = {
    "centralized": "tab:gray",
    "layered_rand": "tab:blue",
    "coin_rand": "tab:green",
    "ring_rand": "tab:red",
}
METRIC_LABELS = {
    "total_msgs": "Total messages (message complexity)",
    "max_rcv_load": "MaxRcvLoad",
    "max_msg_load": "MaxMsgLoad",
    "rounds": "Rounds",
}


def _label(algorithm: str, variant: str) -> str:
    return f"{algorithm} ({variant})" if variant else algorithm


def _select(df: pd.DataFrame, w_factor: str | None, adversary: str | None) -> pd.DataFrame:
    if w_factor is not None:
        df = df[df["w_factor"] == w_factor]
    if adversary is not None:
        df = df[df["adversary"] == adversary]
    if df.empty:
        raise ValueError(f"no data for w_factor={w_factor!r}, adversary={adversary!r}")
    return df


def _save(fig, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def _style(algorithm: str) -> dict:
    return {"color": COLORS.get(algorithm), "marker": "o", "capsize": 3, "linewidth": 1.5}


W_LABELS = {
    "n_squared": "w = n²",
    "n_squared_log_n": "w = n² log n",
    "n_cubed": "w = n³",
    "other": "w = other",
}


def _w_factors(data: pd.DataFrame, w_factor: str | None) -> list[str]:
    """The w rules to draw as panels: the one requested, or every rule with at least two n values."""
    if w_factor is not None:
        return [w_factor]
    present = set(data["w_factor"])
    ordered = [f for f in W_LABELS if f in present]
    return [f for f in ordered if data[data["w_factor"] == f]["n"].nunique() >= 2]


def _panel_title(details: list[str | None]) -> str:
    return ", ".join(x for x in details if x)


def plot_metric_vs_n(
    df: pd.DataFrame,
    metric: str,
    path: str | Path,
    w_factor: str | None = None,
    adversary: str | None = None,
) -> Path:
    """Mean metric (error bars: std over seeds) against n, one line per algorithm.

    With `w_factor=None` there is one panel per w rule, side by side on a shared y-axis so the
    effect of w is visible; otherwise a single panel for the given rule.
    """
    data = _select(df, w_factor, adversary)
    factors = _w_factors(data, w_factor)
    if not factors:
        raise ValueError("no w rule has at least two n values")
    fig, axes = plt.subplots(1, len(factors), figsize=(5.4 * len(factors) + 1, 4.6), sharey=True, squeeze=False)
    for ax, factor in zip(axes[0], factors):
        panel = data[data["w_factor"] == factor]
        grouped = panel.groupby(["algorithm", "variant", "n"])[metric].agg(["mean", "std"]).reset_index()
        for (algorithm, variant), g in grouped.groupby(["algorithm", "variant"]):
            ax.errorbar(g["n"], g["mean"], yerr=g["std"].fillna(0), label=_label(algorithm, variant), **_style(algorithm))
        ax.set_xscale("log", base=2)
        ax.set_yscale("log")
        ax.set_xlabel("n (processors)")
        ax.set_title(W_LABELS.get(factor, factor))
        ax.grid(True, which="both", alpha=0.3)
    axes[0][0].set_ylabel(METRIC_LABELS.get(metric, metric))
    axes[0][0].legend()
    fig.suptitle(f"{METRIC_LABELS.get(metric, metric)} vs n" + (f" ({adversary})" if adversary else ""), fontsize=13)
    return _save(fig, path)


def plot_normalized(
    df: pd.DataFrame,
    metric: str,
    model: str,
    path: str | Path,
    w_factor: str | None = None,
    adversary: str | None = None,
) -> Path:
    """Metric divided by a growth model. A flat line means the model captures the growth."""
    data = _select(df, w_factor, adversary)
    factors = _w_factors(data, w_factor)
    if not factors:
        raise ValueError("no w rule has at least two n values")
    fig, axes = plt.subplots(1, len(factors), figsize=(5.4 * len(factors) + 1, 4.6), sharey=True, squeeze=False)
    for ax, factor in zip(axes[0], factors):
        panel = data[data["w_factor"] == factor]
        points = panel.groupby(["algorithm", "variant", "n", "w"], as_index=False)[metric].mean()
        f = MODELS[metric][model](points["n"].to_numpy(float), points["w"].to_numpy(float))
        points["ratio"] = points[metric] / f
        for (algorithm, variant), g in points.groupby(["algorithm", "variant"]):
            ax.plot(g["n"], g["ratio"], label=_label(algorithm, variant), color=COLORS.get(algorithm), marker="o")
        ax.set_xscale("log", base=2)
        ax.set_xlabel("n (processors)")
        ax.set_title(W_LABELS.get(factor, factor))
        ax.grid(True, which="both", alpha=0.3)
    axes[0][0].set_ylabel(f"{METRIC_LABELS.get(metric, metric)} / ({model})")
    axes[0][0].legend()
    fig.suptitle(f"Growth check against {model} (flat = good fit)" + (f", {adversary}" if adversary else ""), fontsize=13)
    return _save(fig, path)


def plot_metric_vs_w(df: pd.DataFrame, metric: str, path: str | Path, adversary: str | None = None) -> Path:
    """Mean metric against w for each n that was run with several w values (one panel per n)."""
    data = _select(df, None, adversary)
    sizes = [n for n, g in data.groupby("n") if g["w"].nunique() >= 2]
    if not sizes:
        raise ValueError("needs several w values per n (see configs/growth.yaml)")
    fig, axes = plt.subplots(1, len(sizes), figsize=(5.4 * len(sizes) + 1, 4.6), sharey=False, squeeze=False)
    for ax, n in zip(axes[0], sizes):
        grouped = data[data["n"] == n].groupby(["algorithm", "variant", "w"])[metric].agg(["mean", "std"]).reset_index()
        for (algorithm, variant), g in grouped.groupby(["algorithm", "variant"]):
            ax.errorbar(g["w"], g["mean"], yerr=g["std"].fillna(0), label=_label(algorithm, variant), **_style(algorithm))
        ax.set_xscale("log", base=2)
        ax.set_yscale("log")
        ax.set_xlabel("w (trigger threshold)")
        ax.set_title(f"n = {n}")
        ax.grid(True, which="both", alpha=0.3)
    axes[0][0].set_ylabel(METRIC_LABELS.get(metric, metric))
    axes[0][0].legend()
    fig.suptitle(f"{METRIC_LABELS.get(metric, metric)} vs w" + (f" ({adversary})" if adversary else ""), fontsize=13)
    return _save(fig, path)


def plot_layer_load(
    layers: pd.DataFrame,
    path: str | Path,
    n: int | None = None,
    w_factor: str | None = "n_squared",
    adversary: str | None = None,
    metric: str = "max_rcv_load",
) -> Path:
    """Per-layer load (busiest processor in each layer, mean over seeds) at one n."""
    data = _select(layers, w_factor, adversary)
    n = n or int(data["n"].max())
    data = data[data["n"] == n]
    grouped = data.groupby(["algorithm", "variant", "layer"])[metric].mean().reset_index()
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for (algorithm, variant), g in grouped.groupby(["algorithm", "variant"]):
        ax.plot(g["layer"], g[metric], label=_label(algorithm, variant), color=COLORS.get(algorithm), marker="o")
    ax.set_yscale("log")
    ax.set_xlabel("layer (0 = root / master)")
    ax.set_ylabel(METRIC_LABELS.get(metric, metric) + " (busiest processor in layer)")
    ax.set_title(f"Per-layer load at n = {n}")
    ax.set_xticks(sorted(grouped["layer"].unique()))
    ax.grid(True, which="both", alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_rounds_vs_w(df: pd.DataFrame, path: str | Path, adversary: str | None = None) -> Path:
    """Rounds against w on a log axis, with log2(w) as the predicted growth."""
    data = _select(df, None, adversary)
    points = data.groupby(["algorithm", "variant", "w"], as_index=False)["rounds"].mean()
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for (algorithm, variant), g in points.groupby(["algorithm", "variant"]):
        ax.plot(g["w"], g["rounds"], label=_label(algorithm, variant), color=COLORS.get(algorithm), marker="o", linestyle="")
    ws = np.sort(points["w"].unique())
    ax.plot(ws, np.log2(ws), "k--", label="log2 w")
    ax.set_xscale("log", base=2)
    ax.set_xlabel("w (trigger threshold)")
    ax.set_ylabel("rounds")
    ax.set_title("Rounds vs w")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend()
    return _save(fig, path)
