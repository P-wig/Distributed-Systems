# System Architecture

How the simulator is put together, following the design in [PROJECT_PLAN.md](../PROJECT_PLAN.md) (section 4.1). Source lives in `src/dtc/`.

Status key: ✅ implemented, ⏳ planned (file exists as a stub).

## 1. Component table

| Piece | File | What it does | Status |
|---|---|---|---|
| Seeded randomness | [core/rng.py](../src/dtc/core/rng.py) | `make_rng(seed, stream)` gives the algorithm and the adversary separate random streams. Changing the algorithm doesn't change the trigger sequence. | ✅ |
| Fully connected network | [core/network.py](../src/dtc/core/network.py) | `Network(n)` lets any processor `send` to any other and counts every message. Trees and rings are overlays in `algorithms/layout.py`. | ✅ |
| Metrics | [core/metrics.py](../src/dtc/core/metrics.py) | Per-processor sent and received counts, from which total messages, MaxRcvLoad and MaxMsgLoad are computed. | ✅ |
| Processor base class | [core/processor.py](../src/dtc/core/processor.py) | The `on_trigger()` and `on_message()` hooks that algorithms fill in. | ✅ |
| Engine | [core/engine.py](../src/dtc/core/engine.py) | Gives the adversary's next trigger to a processor, finishes all messages it causes, then repeats. Stops at the alert or after `w` triggers. | ✅ |
| Algorithm interface | [algorithms/base.py](../src/dtc/algorithms/base.py), [registry.py](../src/dtc/algorithms/registry.py) | An abstract `Algorithm` with `create_processors`, `raise_alert` and `start_round`. A registry maps names like `"coin_rand"` to classes. | ✅ |
| Adversaries | [adversary/oblivious.py](../src/dtc/adversary/oblivious.py), [base.py](../src/dtc/adversary/base.py), [\_\_init\_\_.py](../src/dtc/adversary/__init__.py) | `uniform`, `single_node`, `few_nodes`, `bursty` and `permutation`, matching the names in the configs. | ✅ |
| Trial creation | [experiments/config.py](../src/dtc/experiments/config.py) | `TrialSpec` is one trial. `compute_w` turns `w_factor` into `w`, and `expand_trials` expands a YAML config into every trial. | ✅ |
| Trial execution | [experiments/run.py](../src/dtc/experiments/run.py) | `run_trial(spec)` builds everything, runs it, and returns a `TrialResult` matching [DATA_FORMATS.md](DATA_FORMATS.md). `run_trial_detailed` also returns per-layer load. | ✅ |
| Experiment CLI (parallel trials, CSV output) | [experiments/run.py](../src/dtc/experiments/run.py) `main()` | `dtc-experiment CONFIG` runs every trial across worker processes and writes `data/results/<name>.csv` and `<name>_layers.csv`. Names are validated before any trial runs. | ✅ |
| Layouts (tree and ring overlays) | [algorithms/layout.py](../src/dtc/algorithms/layout.py) | Heap-ordered tree layers (any `n`, exact paper layout when `n = 2^L - 1` or `2^L`) and ring order. | ✅ |
| Centralized baseline | [algorithms/centralized.py](../src/dtc/algorithms/centralized.py) | Deterministic master-based counter. | ✅ |
| LayeredRand, CoinRand, RingRand | [layered_rand.py](../src/dtc/algorithms/layered_rand.py), [coin_rand.py](../src/dtc/algorithms/coin_rand.py), [ring_rand.py](../src/dtc/algorithms/ring_rand.py) | The three algorithms (sequential model). LayeredRand and CoinRand share the tree end-of-round in [tree_round.py](../src/dtc/algorithms/tree_round.py). | ✅ |
| Randomness hooks | [derand/parent_selection.py](../src/dtc/derand/parent_selection.py), [collection_policy.py](../src/dtc/derand/collection_policy.py) | `ParentSelector` and `CollectionPolicy` interfaces, with the paper's random versions and the deterministic variants below. | ✅ |
| Derandomized variants | [derand/](../src/dtc/derand) | `ParentSelector` variants (round robin, staggered round robin, hashed, two-choice feedback) for LayeredRand and CoinRand; `CollectionPolicy` variants (every k-th trigger, staggered, hashed) for RingRand; a name-to-variant [registry](../src/dtc/derand/registry.py). Selected with `variants:` in a config. | ✅ |
| Adaptive adversary | [adversary/adaptive.py](../src/dtc/adversary/adaptive.py) | Knows the deterministic rule: herds coins onto one processor, or dodges every Collection. Reads what a trigger would do through `Algorithm.trigger_outcome`. | ✅ |
| Traces | [core/trace.py](../src/dtc/core/trace.py) | Optional JSONL event traces for the demo. | ⏳ |
| Analysis | [analysis/load.py](../src/dtc/analysis/load.py), [fits.py](../src/dtc/analysis/fits.py), [plots.py](../src/dtc/analysis/plots.py), [highlights.py](../src/dtc/analysis/highlights.py), [derand.py](../src/dtc/analysis/derand.py), [report.py](../src/dtc/analysis/report.py) | Load CSVs, summarize, fit growth models, and draw message, load, per-layer, rounds, presentation highlight and derandomization figures. Run with `python -m dtc.analysis NAME`. | ✅ |
| Demo | [demo/app.py](../demo/app.py) | Streamlit app that imports `dtc` directly. | ⏳ |

## 2. Package layers

Arrows mean "imports from". `core` imports nothing from the other packages, so the simulator stays independent of any particular algorithm.

```mermaid
flowchart TD
    cfg[/"configs/*.yaml"/] --> experiments
    subgraph experiments["dtc.experiments"]
        config["config.py<br/>TrialSpec, expand_trials"]
        run["run.py<br/>run_trial, CLI"]
    end
    subgraph algorithms["dtc.algorithms"]
        registry["registry.py"]
        base["base.py<br/>Algorithm"]
        impls["centralized, layered_rand,<br/>coin_rand, ring_rand"]
        layout["layout.py"]
    end
    subgraph adversary["dtc.adversary"]
        advbase["base.py"]
        obl["oblivious.py"]
        adapt["adaptive.py"]
    end
    subgraph core["dtc.core"]
        engine["engine.py"]
        network["network.py"]
        processor["processor.py"]
        metrics["metrics.py"]
        rng["rng.py"]
        outcome["outcome.py"]
    end
    derand["dtc.derand<br/>parent_selection, collection_policy,<br/>registry"]
    analysis["dtc.analysis"]
    demo["demo/app.py (planned)"]

    run --> config
    run --> registry
    run --> obl
    run --> adapt
    run --> derand
    run --> engine
    run --> rng
    registry --> base
    impls --> base
    impls --> layout
    impls --> derand
    base --> processor
    base --> network
    base --> outcome
    obl --> advbase
    adapt --> advbase
    adapt -. "trigger_outcome" .-> base
    engine --> network
    network --> metrics
    run -- "CSV" --> results[("data/results/*.csv")]
    results --> analysis
    analysis --> figs[/"figures/"/]
    demo --> run
```

## 3. How one trial runs

This is `run_trial(spec)`. Every step marked "counts" goes through `Network.send`, which is the only place messages are counted.

```mermaid
flowchart TD
    A["YAML config<br/>algorithms x n x adversaries x seeds"] --> B["expand_trials()<br/>list of TrialSpec"]
    B --> C["run_trial(spec)"]
    C --> D["Create Metrics(n) and Network(n)"]
    C --> E["make_rng(seed, 'algorithm')<br/>make_rng(seed, 'adversary')"]
    E --> F["Algorithm.setup(network)<br/>creates n Processors, attaches them"]
    E --> G["make_adversary(name, n, w, rng)"]
    D --> F
    F --> H
    G --> H
    subgraph H["run_simulation (engine loop, up to w triggers)"]
        direction TB
        H1["adversary.next_node()"] --> H2["processor.on_trigger()"]
        H2 --> H3["network.deliver_all()<br/>processors send and receive<br/>messages until the queue is empty"]
        H3 --> H4{"alert_fired?"}
        H4 -- no --> H1
    end
    H4 -- yes --> R["SimulationResult"]
    H -- "w triggers, no alert" --> R
    R --> S["TrialResult row<br/>rounds, total_msgs, MaxRcvLoad, MaxMsgLoad"]
    S --> T[("CSV: data/results/")]
```

## 4. Message flow inside one trigger

```mermaid
sequenceDiagram
    participant E as Engine
    participant Adv as Adversary
    participant P as Processor x
    participant N as Network
    participant M as Metrics
    participant Q as Processor y

    E->>Adv: next_node()
    Adv-->>E: x
    E->>P: on_trigger()
    P->>N: send(x, y, kind)
    N->>M: record_message(x, y, kind)
    Note over N: self-sends are queued but not counted
    E->>N: deliver_all()
    N->>Q: on_message(msg)
    Q->>N: send(y, z, kind) if the algorithm needs more messages
    Note over N: loop until the queue is empty, then the next trigger
    E->>E: algorithm.alert_fired?
```

## 5. Algorithm lifecycle (all algorithms share this shape)

```mermaid
flowchart LR
    S["Round starts<br/>w_hat = remaining triggers"] --> T["Processors count triggers<br/>and send rough updates"]
    T --> U{"About half of<br/>w_hat seen?"}
    U -- no --> T
    U -- yes --> V["End of round:<br/>exact count w'"]
    V --> W["w_hat = w_hat - w'"]
    W --> X{"w_hat <= 0?"}
    X -- no --> S
    X -- yes --> Y["raise_alert()"]
```

The algorithms differ in the second and third boxes. See [ALGORITHMS.md](ALGORITHMS.md) for each one.

## 6. Build order (from the plan, sections 4.1 and 6)

```mermaid
flowchart LR
    P2["Phase 2<br/>core, metrics, baseline ✅"] --> P3["Phase 3<br/>LayeredRand, CoinRand<br/>(sequential) ✅"]
    P3 --> P4["Phase 4<br/>RingRand<br/>(sequential) ✅"]
    P4 --> P5["Phase 5<br/>concurrency layer<br/>(queues, round numbers)"]
    P5 --> P6["Phase 6<br/>comparison experiments,<br/>plots ✅ (tooling)"]
    P6 --> P7["Phase 7<br/>derandomized variants,<br/>adaptive adversary ✅"]
    P7 --> P8["Phase 8<br/>report"]
```

## 7. Design decisions

- **Sequential delivery.** Each trigger and all its resulting messages finish before the next trigger arrives. The concurrency layer (paper Section 6) will change delivery in `Network.deliver_all`.
- **Complete graph, overlays on top.** `Network` has no adjacency. Trees and rings are defined in `layout.py` and used by the algorithms.
- **Self-messages are free.** A processor messaging itself is delivered but not counted, because one processor can play both a leaf and an internal role in CoinRand.
- **Separate random streams.** The adversary and the algorithm use different streams from the same seed, so algorithms can be compared on identical trigger sequences.
- **Variants plug into two seams.** Each algorithm declares its one random choice (`Algorithm.randomness`: `"parent"` or `"collection"`), and a variant name installs a `ParentSelector` or `CollectionPolicy` through the algorithm's constructor. Deterministic rules also expose `peek`, the next choice without advancing, which is what an adaptive adversary that knows the rule can compute. Random rules have no `peek`.
- **The adaptive adversary only sees what is predictable.** It reads the algorithm through `Algorithm.trigger_outcome`. Against the paper's random choices nothing is predictable, so it falls back to putting every trigger on one processor.
- **Any `n`.** The paper assumes `n = 2^L - 1` (LayeredRand) and `n = 2^L` (CoinRand). The layouts allow a partially filled last layer, so the shipped configs (`n = 15`, `16`, `64`, ...) all run, and the paper's layout is reproduced exactly for its `n`. LayeredRand uses the actual layer count in place of `log(n+1)` and CoinRand uses `L = floor(log2 n)` internal layers. The paper's no-stall arguments (Sections 3.2, 4.2, 4.6) still hold, and `tests/unit/test_layout.py` checks them numerically. The constants in the load bounds can differ slightly for non-paper `n`.
