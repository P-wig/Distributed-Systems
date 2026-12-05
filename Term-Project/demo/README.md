# Demo: live load race

All four algorithms (Centralized, LayeredRand, CoinRand, RingRand) count the same triggers at once. Each bar is a processor and its height is the messages that processor has handled, so you can watch the load build up. It runs the same simulator as the experiments (`dtc.experiments.live.LiveTrial`, which builds trials with the same `build_trial` as `dtc-experiment`).

```
uv sync --extra demo
.venv\Scripts\streamlit run demo/app.py
```

## Using it

1. Pick an **adversary**: uniform, few_nodes, single_node or adaptive.
2. Press **Start race**. The four lanes advance together and a results table fills in underneath.
3. When it finishes, press **Race again**. It runs the same setup with the next seed (untick "New seed for each race" to repeat the same race). You can pick a different adversary first.

The adversary can also be switched while a race is running; the algorithms keep their state and the remaining triggers come from the new adversary. The caption under the progress bar records each switch.

| Sidebar option | What it does |
|---|---|
| Processors (n) | 16 to 256 (default 64). |
| Triggers to count | `w = n^2` or `w = n^2 log n`. |
| Random choices | Replace the random choice in LayeredRand, CoinRand and RingRand with round robin, staggered round robin or hashed (Centralized makes no random choice). |
| Seed, new seed for each race | Base seed; each race adds one to it. |
| Show per processor | Messages received, or sent plus received. |
| Same y-axis | All lanes share a y-axis, so Centralized towers over the others. |
| Run time | About how long a race takes (5 to 60 s). |

Pause/Resume stops and continues a running race.

## Suggested run for the presentation

1. Uniform at n = 64: one bar towers over the rest in Centralized. Compare total messages (Centralized is lowest) with MaxRcvLoad (Centralized is highest) in the results table.
2. Race again with **few_nodes** or **single_node** and "Show per processor" set to **sent + received**: LayeredRand and CoinRand's busiest processors rise, RingRand's do not.
3. Set **Random choices** to **round robin** and the adversary to **adaptive**: CoinRand's load climbs above its random version (the study at n = 256 gives 465 against 163).
4. Set **Random choices** to **hashed** and the adversary to **adaptive** (n of 64 or more): RingRand never starts a Collection and the alert is missed. With **round robin**, RingRand raises the alert but sends many more messages.

Adaptive trials scan every processor for each coin, so keep n at 64 or less for a quick live run. A slow lane holds the others back so the lanes stay in step.

## Code

- `app.py`: the page and the animation loop.
- `components/load_chart.py`: the per-processor bar chart, colours and labels.
- `src/dtc/experiments/live.py`: `LiveTrial`, a trial that advances a few triggers at a time and can swap its adversary. Tested in `tests/unit/test_live.py`; the page is smoke-tested in `tests/unit/test_demo_app.py`.

Trace replay from `data/traces/` (see [../docs/DATA_FORMATS.md](../docs/DATA_FORMATS.md)) is not implemented.
