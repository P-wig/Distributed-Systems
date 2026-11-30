"""Load and validate YAML experiment configs from configs/, and expand them into trials."""

import math
from dataclasses import dataclass
from pathlib import Path

import yaml

from dtc.algorithms.registry import ALGORITHMS
from dtc.derand.registry import VARIANT_NAMES, supports

W_FACTORS = {
    "n_squared": lambda n: n**2,
    "n_squared_log_n": lambda n: n**2 * math.ceil(math.log2(n)),
    "n_cubed": lambda n: n**3,
}

# w = n^3 is infeasible beyond this size (about 7e10 triggers at n = 4096); see PROJECT_PLAN.md 4.3.
N_CUBED_MAX_N = 256


def compute_w(n: int, w_factor: str) -> int:
    try:
        return W_FACTORS[w_factor](n)
    except KeyError:
        raise ValueError(f"unknown w_factor {w_factor!r}; options: {sorted(W_FACTORS)}") from None


@dataclass(frozen=True)
class TrialSpec:
    """Everything needed to reproduce one simulation run."""

    algorithm: str
    n: int
    w: int
    adversary: str
    seed: int
    variant: str = ""


@dataclass(frozen=True)
class ExperimentConfig:
    name: str
    algorithms: list[str]
    n: list[int]
    w_factors: list[str]
    adversaries: list[str]
    seeds: int
    variants: list[str]


def load_config(path: str | Path) -> ExperimentConfig:
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    missing = {"name", "algorithms", "n", "w_factor", "adversaries", "seeds"} - raw.keys()
    if missing:
        raise ValueError(f"{path}: missing keys {sorted(missing)}")
    w_factor = raw["w_factor"]
    w_factors = [w_factor] if isinstance(w_factor, str) else list(w_factor)
    for factor in w_factors:
        compute_w(2, factor)  # validates the name
    too_big = [n for n in raw["n"] if n > N_CUBED_MAX_N]
    if "n_cubed" in w_factors and too_big:
        raise ValueError(f"{path}: w_factor n_cubed is only allowed for n <= {N_CUBED_MAX_N}, got {too_big}")
    variants = [str(v) for v in raw.get("variants") or [""]]
    unknown = [v for v in variants if v and v not in VARIANT_NAMES]
    if unknown:
        raise ValueError(f"{path}: unknown variant(s) {unknown}; available: {VARIANT_NAMES}")
    return ExperimentConfig(
        name=raw["name"],
        algorithms=list(raw["algorithms"]),
        n=list(raw["n"]),
        w_factors=w_factors,
        adversaries=list(raw["adversaries"]),
        seeds=int(raw["seeds"]),
        variants=variants,
    )


def expand_trials(cfg: ExperimentConfig) -> list[TrialSpec]:
    """Cross product of algorithm x variant x n x w_factor x adversary x seed (seeds 0..seeds-1).

    A variant is skipped for algorithms whose random choice it does not replace (for example
    `load_feedback` has no meaning for RingRand). The empty variant is the original algorithm.
    """
    return [
        TrialSpec(algorithm, n, compute_w(n, w_factor), adversary, seed, variant)
        for algorithm in cfg.algorithms
        for variant in cfg.variants
        if _applies(algorithm, variant)
        for n in cfg.n
        for w_factor in cfg.w_factors
        for adversary in cfg.adversaries
        for seed in range(cfg.seeds)
    ]


def _applies(algorithm: str, variant: str) -> bool:
    cls = ALGORITHMS.get(algorithm)
    return cls is None or supports(cls, variant)  # unknown names are reported later by the runner
