"""Run an experiment config over all trials (in parallel) and write CSV to data/results/."""

import argparse
import csv
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from dtc.adversary import ADVERSARIES, make_adversary
from dtc.algorithms.registry import ALGORITHMS, get_algorithm
from dtc.core.engine import run_simulation
from dtc.core.metrics import Metrics
from dtc.core.network import Network
from dtc.core.rng import make_rng
from dtc.derand.registry import variant_kwargs
from dtc.experiments.config import ExperimentConfig, TrialSpec, expand_trials, load_config

# Measured single-core speed on a laptop-class CPU; only used for the printed time estimate.
TRIGGERS_PER_SECOND = 1_000_000


@dataclass(frozen=True)
class TrialResult:
    """One CSV row; columns match docs/DATA_FORMATS.md."""

    algorithm: str
    variant: str
    n: int
    w: int
    adversary: str
    seed: int
    alert_fired: bool
    triggers_at_alert: int
    rounds: int
    total_msgs: int
    max_rcv_load: int
    max_msg_load: int

    def as_row(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class LayerLoad:
    """Load of one layer in one trial; columns match docs/DATA_FORMATS.md."""

    algorithm: str
    variant: str
    n: int
    w: int
    adversary: str
    seed: int
    layer: int
    processors: int
    sent: int
    received: int
    max_rcv_load: int
    max_msg_load: int


def build_trial(spec: TrialSpec):
    """Create the metrics, network, algorithm and adversary for `spec`, ready to receive triggers."""
    metrics = Metrics(spec.n)
    network = Network(spec.n, metrics)
    algorithm_cls = get_algorithm(spec.algorithm)
    kwargs = variant_kwargs(algorithm_cls, spec.variant, spec.n)
    algorithm = algorithm_cls(spec.n, spec.w, make_rng(spec.seed, "algorithm"), **kwargs)
    algorithm.setup(network)
    adversary = make_adversary(spec.adversary, spec.n, spec.w, make_rng(spec.seed, "adversary"))
    adversary.bind(network, algorithm)
    return metrics, network, algorithm, adversary


def run_trial_detailed(spec: TrialSpec) -> tuple[TrialResult, list[LayerLoad]]:
    """Build the network, algorithm and adversary for `spec`, run it, and collect metrics."""
    metrics, network, algorithm, adversary = build_trial(spec)
    result = run_simulation(algorithm, network, adversary, spec.w)
    trial = TrialResult(
        algorithm=spec.algorithm,
        variant=spec.variant,
        n=spec.n,
        w=spec.w,
        adversary=spec.adversary,
        seed=spec.seed,
        alert_fired=result.alert_fired,
        triggers_at_alert=result.triggers_delivered,
        rounds=metrics.rounds,
        total_msgs=metrics.total_msgs,
        max_rcv_load=metrics.max_rcv_load,
        max_msg_load=metrics.max_msg_load,
    )
    return trial, _layer_loads(spec, algorithm, metrics)


def run_trial(spec: TrialSpec) -> TrialResult:
    return run_trial_detailed(spec)[0]


def _layer_loads(spec: TrialSpec, algorithm, metrics: Metrics) -> list[LayerLoad]:
    members: dict[int, list[int]] = {}
    for pid in range(spec.n):
        members.setdefault(algorithm.layer_of(pid), []).append(pid)
    rows = []
    for layer, pids in sorted(members.items()):
        rows.append(
            LayerLoad(
                algorithm=spec.algorithm,
                variant=spec.variant,
                n=spec.n,
                w=spec.w,
                adversary=spec.adversary,
                seed=spec.seed,
                layer=layer,
                processors=len(pids),
                sent=sum(metrics.sent[p] for p in pids),
                received=sum(metrics.received[p] for p in pids),
                max_rcv_load=max(metrics.received[p] for p in pids),
                max_msg_load=max(metrics.sent[p] + metrics.received[p] for p in pids),
            )
        )
    return rows


def validate_trials(trials: list[TrialSpec]) -> None:
    """Fail fast, before any simulation time is spent, on names the runner cannot execute."""
    unknown = sorted({t.algorithm for t in trials} - set(ALGORITHMS))
    if unknown:
        raise KeyError(f"unknown algorithm(s) {unknown}; registered: {sorted(ALGORITHMS)}")
    unknown = sorted({t.adversary for t in trials} - set(ADVERSARIES))
    if unknown:
        raise KeyError(f"unknown adversary(ies) {unknown}; available: {sorted(ADVERSARIES)}")
    for algorithm, variant in {(t.algorithm, t.variant) for t in trials}:
        variant_kwargs(ALGORITHMS[algorithm], variant, 2)  # raises for unknown or inapplicable variants


def _write_csv(path: Path, rows: list, row_type: type) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=[fld.name for fld in fields(row_type)])
        writer.writeheader()
        writer.writerows(asdict(r) for r in rows)


def run_experiment(
    cfg: ExperimentConfig,
    out_dir: str | Path = "data/results",
    workers: int | None = None,
    progress: bool = True,
) -> tuple[Path, Path]:
    """Run every trial of `cfg` and write `<name>.csv` and `<name>_layers.csv` to `out_dir`.

    Rows are written in trial order, so the output does not depend on the worker count.
    """
    trials = expand_trials(cfg)
    validate_trials(trials)
    workers = max(1, workers or os.cpu_count() or 1)
    if progress:
        triggers = sum(t.w for t in trials)
        eta = triggers / TRIGGERS_PER_SECOND / min(workers, len(trials))
        print(
            f"{cfg.name}: {len(trials)} trials, {triggers / 1e6:.1f}M triggers, "
            f"~{eta:.0f}s on {workers} worker(s)",
            file=sys.stderr,
        )

    outputs: list[tuple[TrialResult, list[LayerLoad]] | None] = [None] * len(trials)
    done = 0
    step = max(1, len(trials) // 10)

    def finished(index: int, output: tuple[TrialResult, list[LayerLoad]]) -> None:
        nonlocal done
        outputs[index] = output
        done += 1
        if progress and (done % step == 0 or done == len(trials)):
            print(f"  {done}/{len(trials)} trials done", file=sys.stderr)

    if workers == 1 or len(trials) == 1:
        for i, spec in enumerate(trials):
            finished(i, run_trial_detailed(spec))
    else:
        order = sorted(range(len(trials)), key=lambda i: -trials[i].w)  # longest first balances load
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(run_trial_detailed, trials[i]): i for i in order}
            for future in as_completed(futures):
                finished(futures[future], future.result())

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    results_path = out / f"{cfg.name}.csv"
    layers_path = out / f"{cfg.name}_layers.csv"
    _write_csv(results_path, [o[0] for o in outputs], TrialResult)
    _write_csv(layers_path, [row for o in outputs for row in o[1]], LayerLoad)
    return results_path, layers_path


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="dtc-experiment", description="Run a DTC experiment config and write CSV results."
    )
    parser.add_argument("config", type=Path, help="YAML config, for example configs/smoke.yaml")
    parser.add_argument("--workers", type=int, default=None, help="worker processes (default: all cores)")
    parser.add_argument("--out-dir", type=Path, default=Path("data/results"), help="output directory")
    args = parser.parse_args(argv)
    try:
        results, layers = run_experiment(load_config(args.config), args.out_dir, args.workers)
    except (KeyError, NotImplementedError, ValueError, FileNotFoundError) as e:
        sys.exit(f"error: {e}")
    print(f"wrote {results}")
    print(f"wrote {layers}")


if __name__ == "__main__":
    main()
