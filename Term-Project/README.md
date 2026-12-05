# Distributed Trigger Counting

Implementation and comparison of LayeredRand, CoinRand and RingRand (the paper's ST-Rand), plus derandomization experiments, all in Python. See [PROJECT_PLAN.md](PROJECT_PLAN.md) for goals and plan, and [tocs2012.pdf](tocs2012.pdf) for the reference paper.

## Layout

| Path | Contents |
|---|---|
| `src/dtc/core/` | Simulation core: processor, network, event engine, metrics, seeded RNG, trace recorder |
| `src/dtc/algorithms/` | Centralized baseline, LayeredRand, CoinRand, RingRand, layouts, registry |
| `src/dtc/derand/` | Derandomized parent-selection and Collection policies |
| `src/dtc/adversary/` | Oblivious trigger distributions and the adaptive adversary |
| `src/dtc/experiments/` | Config loading and the parallel experiment runner |
| `src/dtc/analysis/` | Result loading, plots and growth-rate fits |
| `configs/` | YAML experiment definitions (`smoke`, `comparison`, `derandomization`) |
| `tests/unit/`, `tests/integration/` | Unit tests and end-to-end correctness tests |
| `demo/` | The demo (imports `dtc` directly) |
| `data/results/`, `data/traces/` | Generated CSV results and JSONL traces (git-ignored) |
| `figures/` | Generated plots (git-ignored) |
| `docs/` | Data format reference |
| `report/` | Final report |

## Setup and usage

```
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev,demo]"        # or: uv sync --extra dev --extra demo

pytest
dtc-experiment configs/smoke.yaml    # writes data/results/smoke.csv and smoke_layers.csv
python -m dtc.analysis comparison    # summary tables, growth fits and figures/ from data/results/comparison.csv
streamlit run demo/app.py
```

`dtc-experiment CONFIG [--workers N] [--out-dir DIR]` runs every trial in parallel (all cores by default) and prints a size and time estimate first. Output is identical for any worker count. `python -m dtc.analysis NAME [NAME ...] [--adversary uniform]` accepts config names or CSV paths; several names are combined.

| Config | Purpose | Approx. time (16 cores) |
|---|---|---|
| `smoke` | pipeline check | under 1 s |
| `comparison` | all algorithms, n = 16 to 1024, `w = n^2`, 5 adversaries, 30 seeds | about 1.5 min |
| `growth` | vary `w` at fixed `n` (`n^2`, `n^2 log n`, `n^3`) so the growth fits can separate `log n` from `log w` | about 2 min |
| `scaling` | n = 4096, `w = n^2` (16.8M triggers per trial) | about 1 min |
| `derandomization` | each algorithm's random choice replaced by deterministic rules (and the randomized original as the baseline), against uniform, few-node, single-node and adaptive triggers; n = 16 to 256, 30 seeds | about 3 min |
| `derandomization_large` | the same at n = 1024 (the adaptive adversary scans every processor per coin, so those trials take about 5 min each) | about 6 min |

Results and findings of the derandomization study are in [docs/DERANDOMIZATION.md](docs/DERANDOMIZATION.md).

Simulation speed is about 1M triggers per second per core. `w = n^3` is limited to `n <= 256` (enforced by the config loader), and `w = n^2 log n` at `n = 4096` would take about two hours, so it is not configured.

The demo is the **live load race**: all four algorithms count the same triggers side by side, one bar per processor. Pick an adversary (uniform, few_nodes, single_node, adaptive), start the race, and race again. Optionally replace the random choices with a deterministic rule. See [demo/README.md](demo/README.md).
