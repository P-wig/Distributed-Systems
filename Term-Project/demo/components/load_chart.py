"""Per-processor load chart and summary numbers for one lane of the live race."""

from __future__ import annotations

import plotly.graph_objects as go

# Same colours as the analysis figures (matplotlib's tab palette).
COLORS = {
    "centralized": "#7f7f7f",
    "layered_rand": "#1f77b4",
    "coin_rand": "#2ca02c",
    "ring_rand": "#d62728",
}
ALGORITHM_LABELS = {
    "centralized": "Centralized",
    "layered_rand": "LayeredRand",
    "coin_rand": "CoinRand",
    "ring_rand": "RingRand",
}
VARIANT_LABELS = {
    "": "random (paper)",
    "round_robin": "round robin",
    "staggered_round_robin": "staggered round robin",
    "hashed": "hashed",
    "load_feedback": "two-choice feedback",
}
METRICS = {
    "Messages received": "received",
    "Messages sent + received": "sent_and_received",
}


def lane_title(algorithm: str, variant: str) -> str:
    name = ALGORITHM_LABELS.get(algorithm, algorithm)
    return f"{name} ({VARIANT_LABELS.get(variant, variant)})" if variant else name


def per_processor_load(trial, metric: str) -> list[int]:
    received = trial.metrics.received
    if metric == "received":
        return list(received)
    return [s + r for s, r in zip(trial.metrics.sent, received)]


def load_figure(trial, metric: str, y_max: float | None = None) -> go.Figure:
    """One bar per processor; `y_max` lets two lanes share a y-axis so their bars are comparable."""
    loads = per_processor_load(trial, metric)
    top = max(loads)
    busiest = loads.index(top)
    color = COLORS.get(trial.spec.algorithm, "#7f7f7f")
    fig = go.Figure(
        go.Bar(
            x=list(range(len(loads))),
            y=loads,
            marker_color=color,
            hovertemplate="processor %{x}: %{y:,} messages<extra></extra>",
        )
    )
    fig.update_layout(
        height=300,
        margin=dict(l=10, r=10, t=10, b=10),
        xaxis_title="processor",
        xaxis_range=[-1, len(loads)],
        yaxis_title="messages",
        yaxis_range=[0, max(1.0, (y_max if y_max is not None else top) * 1.15)],
        bargap=0.1,
        showlegend=False,
        annotations=[
            dict(
                x=busiest,
                y=top,
                text=f"busiest: processor {busiest} ({top:,})",
                showarrow=True,
                arrowhead=2,
                ax=0,
                ay=-28,
                font=dict(size=12),
            )
        ]
        if top > 0
        else [],
    )
    return fig
