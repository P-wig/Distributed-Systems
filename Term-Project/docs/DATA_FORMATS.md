# Data Formats

## Experiment results: `data/results/<config name>.csv`

One row per simulation run.

| Column | Type | Meaning |
|---|---|---|
| `algorithm` | string | `centralized`, `layered_rand`, `coin_rand`, `ring_rand` |
| `variant` | string | derandomized variant name, or empty for the original algorithm |
| `n` | int | number of processors |
| `w` | int | trigger threshold |
| `adversary` | string | trigger distribution name |
| `seed` | int | RNG seed for the run |
| `alert_fired` | bool | whether the alert was raised |
| `triggers_at_alert` | int | triggers received when the alert fired (equals `w` for exact algorithms) |
| `rounds` | int | number of rounds |
| `total_msgs` | int | message complexity |
| `max_rcv_load` | int | MaxRcvLoad |
| `max_msg_load` | int | MaxMsgLoad |

Rows are in trial order (algorithm, variant, n, w factor, adversary, seed), so the file is the same for any number of workers.

## Per-layer load: `data/results/<config name>_layers.csv`

One row per trial and layer. The first six columns are the same as above; `sent` and `received` are summed over the processors in the layer.

| Column | Type | Meaning |
|---|---|---|
| `layer` | int | layer index, 0 = root or master |
| `processors` | int | processors in this layer |
| `sent`, `received` | int | messages sent / received by the whole layer |
| `max_rcv_load` | int | MaxRcvLoad of the busiest processor in the layer |
| `max_msg_load` | int | MaxMsgLoad of the busiest processor in the layer |

Layers per algorithm: LayeredRand and CoinRand use heap layers (processors beyond CoinRand's internal layers are leaf-only and form the deepest layer); Centralized has layer 0 = master and 1 = everyone else; RingRand has a single layer 0. Summed over layers, `sent` and `received` each equal `total_msgs`.

## Analysis output: `python -m dtc.analysis`

For input names `A B`, the tag is `A_B`. Written next to the results:

- `data/results/<tag>_summary.csv`: mean, std, min and max of `rounds`, `total_msgs`, `max_rcv_load` and `max_msg_load` per (algorithm, variant, n, w, adversary), plus `runs` and `failure_rate`.
- `data/results/<tag>_fits.csv`: for each algorithm, variant and metric, the constant `c` and the mean and max relative error of `y = c * model(n, w)` for each candidate model, with `best` marking the lowest mean error. Fits use the mean of each (n, w) point and need several distinct (n, w) pairs to separate models, which is why `growth.yaml` varies `w`.
- `figures/<tag>_*.png`: one figure per metric (`total_msgs`, `max_rcv_load`, `max_msg_load`) against `n`, with one panel per `w` rule side by side on a shared y-axis (`*_vs_n.png`); the same metrics against `w` itself, one panel per `n` (`*_vs_w.png`, only when several `w` values were run per `n`); total messages divided by a growth formula (`*_msgs_over_n_logn_logw.png` and `*_msgs_over_n_logn_plus_logw.png`, where a flat line means a good fit); rounds vs w; and per-layer load for the largest `n`.
- `figures/<tag>_highlight_*.png`: presentation figures from [highlights.py](../src/dtc/analysis/highlights.py): `headline` (messages, MaxRcvLoad and MaxMsgLoad vs n), `adversaries` (load per trigger pattern), `tradeoff` (total messages vs MaxRcvLoad), `imbalance` (MaxRcvLoad relative to a perfectly even spread) and `fit_quality` (measured messages vs the best growth formula; needs several `w` per `n`, as in `growth.yaml`). Each is skipped when the data cannot support it.

Loaded data also gets a derived `w_factor` column (`n_squared`, `n_squared_log_n`, `n_cubed` or `other`).

When the results contain derandomized variants (`variant` is not empty), the report also writes:

- `data/results/<tag>_derand_ratios.csv`: mean `rounds`, `total_msgs`, `max_rcv_load` and `max_msg_load` per (algorithm, variant, n, adversary), the `failure_rate`, and `<metric>_vs_random`, the ratio to the randomized original (`variant` empty) facing the same adversary.
- `figures/<tag>_derand_tree.png`, `_derand_ring.png` and `_derand_gap_vs_n.png`: loads and messages per adversary and variant, failure rates, and how the ratio to the random original changes with `n`. The generic figures in that case use only the randomized originals.

In the `variant` column, an empty value is the paper's randomized algorithm. For the `adaptive` adversary against a randomized algorithm, nothing is predictable, so the adversary puts every trigger on one processor (processor n-1); see [DERANDOMIZATION.md](DERANDOMIZATION.md).

## Event traces: `data/traces/*.jsonl` (optional)

One JSON object per line, written by `dtc.core.trace` and used by the demo for replay. Every event has `t` (logical time, integer) and `type`.

| `type` | Extra fields | Meaning |
|---|---|---|
| `config` | `algorithm`, `n`, `w`, `seed`, `layout` | first line of a trace; `layout` describes node positions or layers |
| `trigger` | `node` | a trigger arrived at `node` |
| `msg` | `from`, `to`, `kind`, `round` | a message was sent |
| `round_end` | `round`, `w_hat` | a new round started with initial value `w_hat` |
| `alert` | `triggers` | the alert was raised |

## Experiment configs: `configs/*.yaml`

Keys: `name`, `algorithms`, `variants` (optional list of derandomized variants; `""` is the randomized original; one of `round_robin`, `staggered_round_robin`, `hashed`, `load_feedback`; a variant is skipped for algorithms whose random choice it does not replace), `n` (list), `w_factor` (one of `n_squared`, `n_squared_log_n`, `n_cubed`, or a list of them; `n_cubed` requires every `n <= 256`), `adversaries` (`uniform`, `single_node`, `few_nodes`, `bursty`, `permutation`, `adaptive`), `seeds` (count).
