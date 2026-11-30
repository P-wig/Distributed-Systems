"""Figures and tables for the derandomization study: each variant against the random original.

- `ratio_table`: per (algorithm, variant, n, adversary), the mean metrics and how many times larger
  they are than the randomized original facing the same adversary.
- `plot_tree_variants`: MaxRcvLoad and messages of the tree algorithms, per adversary.
- `plot_ring_variants`: messages, MaxMsgLoad and failure rate of RingRand, per adversary.
- `plot_gap_vs_n`: how the ratio to the random original changes as n grows.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from dtc.analysis.highlights import ADVERSARY_ORDER, _pick_n
from dtc.analysis.plots import _save

VARIANT_ORDER = ["", "round_robin", "staggered_round_robin", "hashed", "load_feedback"]
VARIANT_LABELS = {
    "": "random (paper)",
    "round_robin": "round robin",
    "staggered_round_robin": "staggered round robin",
    "hashed": "hashed",
    "load_feedback": "two-choice feedback",
}
VARIANT_COLORS = {
    "": "tab:gray",
    "round_robin": "tab:red",
    "staggered_round_robin": "tab:orange",
    "hashed": "tab:purple",
    "load_feedback": "tab:cyan",
}
METRICS = ["rounds", "total_msgs", "max_rcv_load", "max_msg_load"]


def has_variants(df: pd.DataFrame) -> bool:
    return bool((df["variant"] != "").any())


def _with_failure(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["failure_rate"] = (~df["alert_fired"]).astype(float)
    return df


def ratio_table(df: pd.DataFrame) -> pd.DataFrame:
    """Mean metrics per (algorithm, variant, n, adversary) and ratios to the random original."""
    keys = ["algorithm", "variant", "n", "adversary"]
    df = _with_failure(df)
    table = df.groupby(keys).agg(runs=("seed", "count"), failure_rate=("failure_rate", "mean"), **{m: (m, "mean") for m in METRICS}).reset_index()
    base = table[table["variant"] == ""].drop(columns=["variant", "runs", "failure_rate"])
    base = base.rename(columns={m: f"{m}_random" for m in METRICS})
    table = table.merge(base, on=["algorithm", "n", "adversary"], how="left")
    for m in METRICS:
        table[f"{m}_vs_random"] = table[m] / table[f"{m}_random"]
    return table.drop(columns=[f"{m}_random" for m in METRICS])


def _variants(df: pd.DataFrame) -> list[str]:
    present = set(df["variant"])
    return [v for v in VARIANT_ORDER if v in present] + sorted(present - set(VARIANT_ORDER))


def _adversaries(df: pd.DataFrame) -> list[str]:
    present = set(df["adversary"])
    return [a for a in ADVERSARY_ORDER if a in present] + sorted(present - set(ADVERSARY_ORDER))


def _short(value: float) -> str:
    if value >= 1e6:
        return f"{value / 1e6:.1f}M"
    if value >= 1e4:
        return f"{value / 1e3:.0f}k"
    if value >= 1e3:
        return f"{value / 1e3:.1f}k"
    return f"{value:.0f}" if value >= 1 else f"{value:.2f}"


def _bars(ax, data: pd.DataFrame, metric: str, title: str, log: bool = True) -> None:
    adversaries, variants = _adversaries(data), _variants(data)
    width = 0.8 / len(variants)
    for i, variant in enumerate(variants):
        means = data[data["variant"] == variant].groupby("adversary")[metric].mean()
        values = [means.get(a, np.nan) for a in adversaries]
        if log:
            values = [v if v > 0 else np.nan for v in values]  # a failed run sends nothing: no bar
        bars = ax.bar(np.arange(len(adversaries)) + (i - (len(variants) - 1) / 2) * width, values, width,
                      color=VARIANT_COLORS.get(variant), label=VARIANT_LABELS.get(variant, variant))
        ax.bar_label(bars, labels=["" if np.isnan(v) else _short(v) for v in values], fontsize=6, rotation=90, padding=2)
    ax.set_xticks(np.arange(len(adversaries)), adversaries)
    ax.set_title(title)
    ax.grid(True, axis="y", which="both", alpha=0.3)
    if log:
        ax.set_yscale("log")
        ax.set_ylim(top=ax.get_ylim()[1] * 2.5)
    else:
        ax.set_ylim(0, 1.15)


def _bar_figure(df: pd.DataFrame, panels: list[tuple[str, str, str, bool]], suptitle: str, path: str | Path) -> Path:
    fig, axes = plt.subplots(1, len(panels), figsize=(6.2 * len(panels), 4.8), squeeze=False)
    for ax, (algorithm, metric, title, log) in zip(axes[0], panels):
        _bars(ax, df[df["algorithm"] == algorithm], metric, title, log)
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=len(labels), fontsize=10, bbox_to_anchor=(0.5, -0.03))
    fig.subplots_adjust(bottom=0.2)
    fig.suptitle(suptitle, fontsize=13)
    return _save(fig, path)


def _at_n(df: pd.DataFrame, n: int | None) -> tuple[pd.DataFrame, int]:
    df = _with_failure(df)
    n = n or _pick_n(df[df["w_factor"] == "n_squared"] if "w_factor" in df else df)
    return df[df["n"] == n], n


def plot_tree_variants(df: pd.DataFrame, path: str | Path, n: int | None = None) -> Path:
    """MaxRcvLoad (both tree algorithms) and total messages (CoinRand) per adversary and variant."""
    data, n = _at_n(df, n)
    present = set(data["algorithm"])
    panels = [
        ("layered_rand", "max_rcv_load", "LayeredRand: MaxRcvLoad", True),
        ("coin_rand", "max_rcv_load", "CoinRand: MaxRcvLoad", True),
        ("coin_rand", "total_msgs", "CoinRand: total messages", True),
    ]
    panels = [p for p in panels if p[0] in present]
    return _bar_figure(data, panels, f"Deterministic parent selection vs the random original at n = {n}", path)


def plot_ring_variants(df: pd.DataFrame, path: str | Path, n: int | None = None) -> Path:
    """RingRand's messages, MaxMsgLoad and failure rate per adversary and variant."""
    data, n = _at_n(df, n)
    panels = [
        ("ring_rand", "total_msgs", "RingRand: total messages", True),
        ("ring_rand", "max_msg_load", "RingRand: MaxMsgLoad", True),
        ("ring_rand", "failure_rate", "RingRand: failure rate (no alert after w triggers)", False),
    ]
    return _bar_figure(data, panels, f"Deterministic Collection rules vs the random original at n = {n}", path)


GAP_PANELS = [
    ("coin_rand", "max_rcv_load", "uniform", "CoinRand MaxRcvLoad, uniform triggers"),
    ("coin_rand", "max_rcv_load", "adaptive", "CoinRand MaxRcvLoad, adaptive adversary"),
    ("ring_rand", "total_msgs", "uniform", "RingRand total messages, uniform triggers"),
]


def plot_gap_vs_n(df: pd.DataFrame, path: str | Path) -> Path:
    """Ratio to the random original against n, one line per variant (1 = no worse than random)."""
    table = ratio_table(df)
    panels = []
    for algorithm, metric, adversary, title in GAP_PANELS:
        sub = table[(table["algorithm"] == algorithm) & (table["adversary"] == adversary) & (table["variant"] != "")]
        if sub["n"].nunique() >= 2:
            panels.append((sub, metric, title))
    if not panels:
        raise ValueError("the gap chart needs several n values")
    fig, axes = plt.subplots(1, len(panels), figsize=(5.6 * len(panels), 4.6), squeeze=False)
    for ax, (sub, metric, title) in zip(axes[0], panels):
        for variant in _variants(sub):
            g = sub[sub["variant"] == variant].sort_values("n")
            ax.plot(g["n"], g[f"{metric}_vs_random"], marker="o", color=VARIANT_COLORS.get(variant), label=VARIANT_LABELS.get(variant, variant))
        ax.axhline(1, color="black", linestyle="--", linewidth=1)
        ax.set_xscale("log", base=2)
        ax.set_yscale("log")
        ax.set_xlabel("n (processors)")
        ax.set_title(title, fontsize=10)
        ax.grid(True, which="both", alpha=0.3)
    axes[0][0].set_ylabel("ratio to the random original (same adversary)")
    axes[0][0].legend(fontsize=8)
    fig.suptitle("Does the gap to randomization grow with n?", fontsize=13)
    return _save(fig, path)


def make_derand_figures(df: pd.DataFrame, figures_dir: Path, tag: str) -> list[Path]:
    """Write every derandomization figure the data supports; return the paths."""
    figures_dir = Path(figures_dir)
    paths = []
    algorithms = set(df["algorithm"])
    if algorithms & {"layered_rand", "coin_rand"}:
        paths.append(plot_tree_variants(df, figures_dir / f"{tag}_derand_tree.png"))
    if "ring_rand" in algorithms:
        paths.append(plot_ring_variants(df, figures_dir / f"{tag}_derand_ring.png"))
    if df["n"].nunique() >= 2:
        paths.append(plot_gap_vs_n(df, figures_dir / f"{tag}_derand_gap_vs_n.png"))
    return paths
