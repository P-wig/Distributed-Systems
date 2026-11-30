"""Fit measured totals against n log n log w and n (log n + log w)."""

import numpy as np
import pandas as pd

LOG = np.log2

# Growth models from the paper's bounds (Figure 1). Each maps arrays (n, w) to predicted scale.
MESSAGE_MODELS = {
    "n log n log w": lambda n, w: n * LOG(n) * LOG(w),
    "n (log n + log w)": lambda n, w: n * (LOG(n) + LOG(w)),
    "n log w": lambda n, w: n * LOG(w),
}
LOAD_MODELS = {
    "log n log w": lambda n, w: LOG(n) * LOG(w),
    "log n + log w": lambda n, w: LOG(n) + LOG(w),
    "n log w": lambda n, w: n * LOG(w),
}
MODELS = {"total_msgs": MESSAGE_MODELS, "max_rcv_load": LOAD_MODELS, "max_msg_load": LOAD_MODELS}


def fit_constant(y: np.ndarray, f: np.ndarray) -> float:
    """Constant c minimizing the sum of squared relative errors ((y - c f) / y)^2."""
    return float(np.sum(f / y) / np.sum((f / y) ** 2))


def fit_models(
    df: pd.DataFrame,
    metric: str = "total_msgs",
    adversary: str | None = None,
    models: dict | None = None,
) -> pd.DataFrame:
    """Fit y = c * model(n, w) per algorithm and variant, using the mean of each (n, w) point.

    Relative error is used so that large n does not dominate. The row with the lowest mean
    relative error per (algorithm, variant) is flagged `best`. Distinguishing models needs
    several distinct (n, w) points; `points` shows how many were used.
    """
    models = models or MODELS[metric]
    if adversary is not None:
        df = df[df["adversary"] == adversary]
    rows = []
    for (algorithm, variant), group in df.groupby(["algorithm", "variant"], sort=True):
        points = group.groupby(["n", "w"], as_index=False)[metric].mean()
        n = points["n"].to_numpy(dtype=float)
        w = points["w"].to_numpy(dtype=float)
        y = points[metric].to_numpy(dtype=float)
        keep = y > 0
        n, w, y = n[keep], w[keep], y[keep]
        if len(y) == 0:
            continue
        group_rows = []
        for name, model in models.items():
            f = model(n, w)
            if np.any(f <= 0):
                continue
            c = fit_constant(y, f)
            rel = np.abs(y - c * f) / y
            group_rows.append(
                {
                    "algorithm": algorithm,
                    "variant": variant,
                    "metric": metric,
                    "model": name,
                    "constant": c,
                    "mean_rel_error": float(rel.mean()),
                    "max_rel_error": float(rel.max()),
                    "points": len(y),
                }
            )
        if group_rows:
            best = min(r["mean_rel_error"] for r in group_rows)
            for r in group_rows:
                r["best"] = r["mean_rel_error"] == best
            rows.extend(group_rows)
    columns = [
        "algorithm", "variant", "metric", "model", "constant",
        "mean_rel_error", "max_rel_error", "points", "best",
    ]  # fmt: skip
    return pd.DataFrame(rows, columns=columns)
