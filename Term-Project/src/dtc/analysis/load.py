"""Read result CSVs into pandas DataFrames and summarize them."""

from pathlib import Path

import pandas as pd

from dtc.experiments.config import W_FACTORS, compute_w

RESULTS_DIR = Path("data/results")
METRICS = ["rounds", "total_msgs", "max_rcv_load", "max_msg_load"]
GROUP_KEYS = ["algorithm", "variant", "n", "w", "adversary"]


def resolve(name_or_path: str | Path, results_dir: Path = RESULTS_DIR, suffix: str = "") -> Path:
    """Accept a path, or a config name such as "comparison" (suffix "_layers" for layer data)."""
    p = Path(name_or_path)
    if p.suffix == ".csv":
        return p
    return results_dir / f"{p.name}{suffix}.csv"


def infer_w_factor(n: int, w: int) -> str:
    for factor in W_FACTORS:
        if compute_w(n, factor) == w:
            return factor
    return "other"


def _read(paths: tuple, suffix: str, results_dir: Path) -> pd.DataFrame:
    if not paths:
        raise ValueError("no result files given")
    frames = [pd.read_csv(resolve(p, results_dir, suffix), keep_default_na=False) for p in paths]
    df = pd.concat(frames, ignore_index=True)
    df["variant"] = df["variant"].astype(str)
    pairs = df[["n", "w"]].drop_duplicates()
    factors = {(n, w): infer_w_factor(n, w) for n, w in pairs.itertuples(index=False)}
    df["w_factor"] = [factors[(n, w)] for n, w in zip(df["n"], df["w"])]
    return df


def load_results(*paths: str | Path, results_dir: Path = RESULTS_DIR) -> pd.DataFrame:
    """Load one or more trial CSVs (by path or config name) into one DataFrame."""
    return _read(paths, "", results_dir)


def load_layers(*paths: str | Path, results_dir: Path = RESULTS_DIR) -> pd.DataFrame:
    """Load the matching `<name>_layers.csv` per-layer load files."""
    return _read(paths, "_layers", results_dir)


def summarize(df: pd.DataFrame, by: list[str] | None = None) -> pd.DataFrame:
    """Mean, std, min and max of each metric per group, plus run count and failure rate."""
    by = by or GROUP_KEYS
    named = {"runs": ("seed", "count"), "failure_rate": ("alert_fired", lambda s: 1.0 - s.mean())}
    for metric in METRICS:
        for stat in ("mean", "std", "min", "max"):
            named[f"{metric}_{stat}"] = (metric, stat)
    return df.groupby(by, sort=True).agg(**named).reset_index()


def layer_summary(layers: pd.DataFrame, by: list[str] | None = None) -> pd.DataFrame:
    """Mean per-layer load across seeds."""
    by = (by or GROUP_KEYS) + ["layer"]
    return (
        layers.groupby(by, sort=True)
        .agg(
            processors=("processors", "first"),
            sent=("sent", "mean"),
            received=("received", "mean"),
            max_rcv_load=("max_rcv_load", "mean"),
            max_msg_load=("max_msg_load", "mean"),
        )
        .reset_index()
    )
