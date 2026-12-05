"""Live load race: all four algorithms count the same triggers at once.

Run from the project root:

    uv sync --extra demo
    .venv\\Scripts\\streamlit run demo/app.py

Each bar is one processor and its height is how many messages it has handled so far. The
simulation is the same code that produced the experiment results (`dtc.experiments.live`).
"""

import math
import time

import pandas as pd
import streamlit as st
from components.load_chart import (
    METRICS,
    VARIANT_LABELS,
    lane_title,
    load_figure,
    per_processor_load,
)

from dtc.algorithms.registry import ALGORITHMS
from dtc.derand.registry import supports
from dtc.experiments.config import TrialSpec, compute_w
from dtc.experiments.live import LiveTrial

ADVERSARIES = {
    "uniform": "Uniform: every trigger goes to a random processor.",
    "few_nodes": "Few nodes: triggers go to only 4 randomly chosen processors.",
    "single_node": "Single node: every trigger goes to one processor.",
    "adaptive": (
        "Adaptive: reads the algorithm's state and aims triggers where a predictable rule is weakest. "
        "Against a random choice it cannot predict anything, so it sends every trigger to one processor."
    ),
}
W_FACTORS = {"n_squared": "w = n²", "n_squared_log_n": "w = n² · ⌈log₂ n⌉"}
ALGORITHM_NAMES = ["centralized", "layered_rand", "coin_rand", "ring_rand"]
RULES = ["", "round_robin", "staggered_round_robin", "hashed"]
FRAME_TIME_BUDGET = 1.0  # seconds one lane may spend on one frame before the screen is refreshed

st.set_page_config(page_title="Live load race", layout="wide")
state = st.session_state
state.setdefault("races", 0)  # races started so far; added to the seed so each race differs
state.setdefault("started", False)
state.setdefault("running", False)


def build_lanes(setup: dict, adversary: str, seed: int) -> list[LiveTrial]:
    w = compute_w(setup["n"], setup["w_factor"])
    lanes = []
    for algorithm in ALGORITHM_NAMES:
        # The rule replaces a random choice, so Centralized (which makes none) keeps the original.
        variant = setup["rule"] if supports(ALGORITHMS[algorithm], setup["rule"]) else ""
        lanes.append(LiveTrial(TrialSpec(algorithm=algorithm, variant=variant, n=setup["n"], w=w, adversary=adversary, seed=seed)))
    return lanes


def summary(lanes: list[LiveTrial]) -> pd.DataFrame:
    rows = []
    for lane in lanes:
        m = lane.metrics
        rows.append(
            {
                "Algorithm": lane_title(lane.spec.algorithm, lane.spec.variant),
                "Total messages": m.total_msgs,
                "MaxRcvLoad": m.max_rcv_load,
                "MaxMsgLoad": m.max_msg_load,
                "Rounds": m.rounds,
                "Result": {"alert": "alert raised", "missed": "MISSED", "running": "counting"}[lane.status],
            }
        )
    return pd.DataFrame(rows)


def render(lanes: list[LiveTrial], slots: list[dict], misc: dict, metric: str, share_axis: bool) -> None:
    y_max = max(max(per_processor_load(lane, metric)) for lane in lanes) if share_axis else None
    state.frame = state.get("frame", 0) + 1
    for lane, slot in zip(lanes, slots):
        m = lane.metrics
        if lane.status == "alert":
            slot["status"].success(f"Alert raised after {lane.delivered:,} of {lane.spec.w:,} triggers.")
        elif lane.status == "missed":
            slot["status"].error(f"Alert MISSED: all {lane.spec.w:,} triggers were delivered and no alert fired.")
        else:
            slot["status"].info(f"Counting: {lane.delivered:,} of {lane.spec.w:,} triggers delivered.")
        slot["numbers"].caption(
            f"Total messages **{m.total_msgs:,}** · MaxRcvLoad **{m.max_rcv_load:,}** · "
            f"MaxMsgLoad **{m.max_msg_load:,}** · Rounds **{m.rounds:,}**"
        )
        slot["chart"].plotly_chart(load_figure(lane, metric, y_max), width="stretch", key=f"load-{state.frame}-{lane.spec.algorithm}")
    behind = min(lane.delivered for lane in lanes)
    w = lanes[0].spec.w
    misc["progress"].progress(behind / w, text=f"{behind:,} of {w:,} triggers")
    history = lanes[0].adversary_history
    misc["history"].caption(
        f"Adversary: {' → '.join(f'{name} (from trigger {at:,})' for at, name in history)} · seed {lanes[0].spec.seed}"
    )
    misc["table"].dataframe(summary(lanes), hide_index=True, width="stretch")


with st.sidebar:
    st.header("Setup")
    n = st.select_slider("Processors (n)", [16, 32, 64, 128, 256], value=64)
    w_factor = st.selectbox("Triggers to count", list(W_FACTORS), format_func=W_FACTORS.get)
    rule = st.selectbox(
        "Random choices",
        RULES,
        format_func=VARIANT_LABELS.get,
        help="Replace the random choice in LayeredRand, CoinRand and RingRand with a deterministic rule. "
        "Centralized makes no random choice.",
    )
    base_seed = int(st.number_input("Seed", min_value=0, value=1, step=1))
    new_seed = st.checkbox("New seed for each race", value=True)
    st.header("Display")
    metric_label = st.selectbox("Show per processor", list(METRICS))
    share_axis = st.checkbox("Same y-axis for all lanes", value=True)
    run_seconds = st.slider("Run time (seconds)", 5, 60, 15)

setup = {"n": n, "w_factor": w_factor, "rule": rule}
metric = METRICS[metric_label]

st.title("Live load race")
st.caption("All four algorithms count the same number of triggers. Each bar is a processor; its height is the messages it has handled.")
adversary = st.radio("Adversary", list(ADVERSARIES), horizontal=True, key="adversary")
st.caption(ADVERSARIES[adversary])


def race_seed() -> int:
    return base_seed + (state.races if new_seed else 0)


if not state.started:  # before the first race the lanes are just a preview of the current setup
    state.lanes = build_lanes(setup, adversary, race_seed())
lanes: list[LiveTrial] = state.lanes
finished = all(lane.finished for lane in lanes)

start_col, pause_col, _ = st.columns([2, 2, 4])
start = start_col.button("Race again" if state.started and finished else "Start race", type="primary", width="stretch")
pause_label = "Pause" if state.running else "Resume"
pause = pause_col.button(pause_label, width="stretch", disabled=not state.started or finished)

if start:
    state.lanes = lanes = build_lanes(setup, adversary, race_seed())
    state.races += 1
    state.started = True
    state.running = True
elif pause:
    state.running = not state.running
elif state.started and not finished:
    for lane in lanes:  # the adversary can be switched while the race is running
        lane.switch_adversary(adversary)

misc = {"progress": st.empty(), "history": st.empty()}
slots = []
for row in range(2):
    for column in st.columns(2):
        lane = lanes[len(slots)]
        with column:
            st.subheader(lane_title(lane.spec.algorithm, lane.spec.variant))
            slots.append({"status": st.empty(), "numbers": st.empty(), "chart": st.empty()})
st.subheader("Results")
misc["table"] = st.empty()
render(lanes, slots, misc, metric, share_axis)

if state.running:
    w = lanes[0].spec.w
    began = time.perf_counter()
    frame_seconds = 0.5  # running estimate of how long one frame takes to compute and draw
    while True:
        unfinished = [lane for lane in lanes if not lane.finished]
        if not unfinished:
            break
        # Size each step from the measured frame time so the whole race takes about `run_seconds`.
        frames_left = max(1.0, (run_seconds - (time.perf_counter() - began)) / frame_seconds)
        behind = min(lane.delivered for lane in unfinished)
        per_frame = max(1, math.ceil((w - behind) / frames_left))
        frame_start = time.perf_counter()
        # Lanes advance together; a slow lane (for example the adaptive adversary) holds the others back.
        target = min(w, behind + per_frame)
        for lane in unfinished:
            lane.advance(target - lane.delivered, seconds=FRAME_TIME_BUDGET)
        render(lanes, slots, misc, metric, share_axis)
        frame_seconds = 0.7 * frame_seconds + 0.3 * (time.perf_counter() - frame_start)
    state.running = False
    st.rerun()  # redraw the buttons: "Race again" replaces "Start race"

with st.expander("How to read this"):
    st.markdown(
        "- **Bars** are processors; **height** is the messages that processor has received (or sent and received).\n"
        "- **Centralized** sends every report to processor 0, so one bar towers over the rest. It has the fewest "
        "total messages but the highest load on one processor.\n"
        "- **CoinRand, LayeredRand and RingRand** spread the work, so the bars stay low and even.\n"
        "- Pick **few_nodes** or **single_node** and show **sent + received**: LayeredRand and CoinRand's busiest "
        "processors rise, RingRand's do not.\n"
        "- Replace the random choices with a **deterministic rule** and pick **adaptive** to see the adversary "
        "aim at it. RingRand with the hashed rule can miss the alert entirely (n of 64 or more).\n"
        "- **Race again** runs the same setup with the next seed."
    )
