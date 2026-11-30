# Derandomization Study

The open question in [PROJECT_PLAN.md](../PROJECT_PLAN.md) (section 5): can LayeredRand, CoinRand and RingRand be replaced by deterministic algorithms with the same (or nearly the same) guarantees? This is a best-effort experimental investigation, not a proof. Numbers below come from the shipped configs `derandomization` (n = 16 to 256, 30 seeds) and `derandomization_large` (n = 1024, 2 seeds); regenerate everything with

```
dtc-experiment configs/derandomization.yaml
dtc-experiment configs/derandomization_large.yaml
python -m dtc.analysis derandomization derandomization_large
```

The tables are in `data/results/derandomization_derandomization_large_derand_ratios.csv` and the figures are `figures/derandomization_derandomization_large_derand_*.png`.

## 1. Where each algorithm uses randomness

| Algorithm | The one random choice | Replaced through |
|---|---|---|
| LayeredRand | which processor in the layer above receives each coin | `ParentSelector` ([parent_selection.py](../src/dtc/derand/parent_selection.py)) |
| CoinRand | the same, plus which node a forwarded coin goes to | `ParentSelector` |
| RingRand | whether a trigger starts a Collection | `CollectionPolicy` ([collection_policy.py](../src/dtc/derand/collection_policy.py)) |

Nothing else is random: thresholds, rounds and the end-of-round count are deterministic. So a variant changes only where load lands (tree algorithms) or when counting happens (RingRand).

## 2. The deterministic variants

| Variant | LayeredRand and CoinRand (parent choice) | RingRand (Collection start) |
|---|---|---|
| `round_robin` | each sender sends its coins to the parents in order, starting at parent 0 | every processor starts a Collection on every k-th local trigger, `k = floor(ŵ / 2n)` |
| `staggered_round_robin` | the same, but sender `i` starts at parent `i` | the same, with processor `i`'s count offset by `i·k/n` |
| `hashed` | parent = fixed 64-bit hash of (sender, coin index, layer, round) | start a Collection when a fixed hash of (processor, local count, round) is below the paper's probability `8 log n / ŵ` |
| `load_feedback` | of two hashed candidates, the one this sender has used less ("two choices", using only the sender's own history) | not applicable |

The plan's seventh idea (hybrid with the centralized scheme) and sixth (small random seed, limited independence) are not implemented.

## 3. The adversary

An **oblivious** adversary fixes the trigger pattern in advance. The experiments use `uniform`, `few_nodes` and `single_node`.

The **adaptive** adversary ([adaptive.py](../src/dtc/adversary/adaptive.py)) is the real test of derandomization: a deterministic rule only counts if it survives an adversary that knows the rule. It reads the system through `Algorithm.trigger_outcome` (what the next trigger at a processor would do) and plays one of three strategies:

- **herd** (rules whose coin target is predictable): feed the sender whose next coin would land on the most loaded processor, so coins pile onto one processor;
- **dodge** (rules whose Collection start is predictable): always feed a processor whose next trigger does not start a Collection;
- **fallback** (the paper's random choices, which are not predictable): put every trigger on one processor.

So against the **randomized** algorithms the adaptive adversary is just a single-node adversary. Its results show only that this particular strategy cannot hurt them, not that no adaptive strategy can.

## 4. Results

Ratios are to the randomized original facing the same adversary (1.0 = no worse). "Adaptive" columns compare a deterministic rule under the adaptive adversary with the random original under its fallback.

### LayeredRand: derandomization is free in these experiments

MaxRcvLoad ratio is between **0.97 and 1.10** for all four variants, all adversaries and n = 16 to 1024, including the adaptive adversary (at most 1.10). All variants stay exact (alert at exactly `w`).

Why this is plausible: every deterministic selector here sends any one sender's coins to the parents evenly (for round robin, any two parents differ by at most one coin from a given sender, tested in `test_derand.py`), so a parent's load is at most its fair share plus one coin per sender. LayeredRand's load is spread across layers (see `*_layer_load.png`), so herding the coins of one layer onto one processor adds little to the overall maximum. This is an explanation consistent with the data, not a proof.

### CoinRand: the choice of rule matters, and the adversary can hurt

MaxRcvLoad ratio to the random original, n = 16 / 64 / 256 / 1024:

| Variant | uniform triggers | single-node triggers | adaptive adversary |
|---|---|---|---|
| `round_robin` | 1.07 / 1.46 / 2.90 / **7.14** | 0.87 / 1.01 / 1.55 / 3.21 | 1.54 / 1.95 / 2.86 / **6.08** |
| `staggered_round_robin` | 0.93 / 0.89 / 0.88 / 0.88 | 0.78 / 0.74 / 0.70 / 0.66 | 1.22 / 1.65 / 1.88 / **2.36** |
| `hashed` | 0.99 / 1.01 / 1.01 / 1.01 | 0.98 / 0.97 / 1.00 / 0.99 | 1.56 / 1.45 / 1.62 / 1.59 |
| `load_feedback` | 0.98 / 0.96 / 0.98 / 0.96 | 0.93 / 0.89 / 0.91 / 0.93 | 1.20 / 1.35 / 1.42 / **1.81** |

1. **Plain round robin fails even against uniform triggers**, and the gap grows with n. All senders start at parent 0, so when each sends only a few coins per round, only the first few parents ever receive anything and their load is about one coin per sender.
2. **Staggering fixes the alignment**: it matches or beats random against every oblivious adversary (it is even better against skewed triggers).
3. **`hashed` and `load_feedback` match random against oblivious adversaries**, which is what a pseudo-random rule should do.
4. **The adaptive adversary beats every deterministic rule**, by 1.6× (`hashed`) to 2.4× (`staggered`) at n = 1024. For `staggered_round_robin`, `load_feedback` and `round_robin` the ratio grew with n over the four sizes tried; for `hashed` it stayed near 1.5 to 1.6. Four points cannot show the asymptotic trend. The adversary also raises total messages to 1.2–2.1× random.

### RingRand: exactness costs messages; pseudo-randomness fails completely

| Variant | exact? | total messages vs random (uniform), n = 16 / 64 / 256 / 1024 | failure rate under the adaptive adversary |
|---|---|---|---|
| `round_robin` (every k-th trigger) | yes, 0 failures in all runs | 1.03 / 2.10 / 5.21 / **14.3** | 0 |
| `staggered_round_robin` | yes, 0 failures | 1.18 / 2.58 / 6.83 / **19.7** | 0 |
| `hashed` | against oblivious adversaries only | 0.97 / 1.01 / 1.01 / 0.95 | **100% for n = 64, 256 and 1024** |

(MaxMsgLoad scales by the same ratios, since a Collection touches every processor equally.)

1. **Every-k-th is exact against any adversary.** With `k = floor(ŵ / 2n)`, in the second half of a round some processor must receive `k` consecutive local triggers (pigeonhole, since `k - 1 < ŵ / 2n`), and `k` consecutive triggers always include a multiple of `k`, so a Collection that sees at least `ŵ / 2` fires before the remaining triggers all arrive. The tests check this against all adversaries.
2. **It is exact but expensive.** A skewed pattern, for example all triggers on one processor, makes a Collection start every `k` triggers, so about `n` Collections of `n` messages each per round (`n²`), against the random rule's `O(n log n)` per round. The measured ratio keeps growing with n (single-node: 1.0 / 2.2 / 5.9 / 17.3), roughly like `n / log n`; staggering does not help and is slightly worse.
3. **`hashed` is a pseudo-random imitation, not derandomization.** It matches the paper's rule against oblivious adversaries, but an adversary that can evaluate the hash simply feeds processors whose next trigger does not start a Collection. Since the start probability is tiny, such a processor always exists and **no Collection ever runs**: the alert never fires (0 messages, 100% failure). The paper's guarantee relies on the adversary being unable to predict the coin flips.

## 5. Summary against the plan's outcomes (section 5.5)

- **A deterministic variant matching the randomized bounds experimentally:** LayeredRand with any of the four rules, in these experiments (against the adversaries tried; no proof).
- **Evidence that a natural deterministic rule fails, with a concrete sequence:**
  - plain round robin on CoinRand (uniform triggers; ratio 7.1 at n = 1024);
  - `hashed` RingRand against the adaptive adversary (100% failure);
  - every deterministic CoinRand rule against the adaptive herding strategy (1.6 to 6.1×).
- **A trade-off characterization:** deterministic RingRand can be made exact, but its message cost relative to the random version grows with n (about 14 to 20× at n = 1024). This fits the plan's observation that the deterministic lower bound on MaxRcvLoad is `Ω(log(w/n))`, but we did not measure against it.

## 6. Limitations

- The adaptive adversary is one greedy heuristic. A stronger one could push the deterministic rules further, and it says nothing about the best attack on the randomized versions.
- n goes up to 1024, `w = n²` only, and the adaptive adversary at n = 1024 has 2 seeds (deterministic rules ignore the seed, so those are repeats).
- The sequential model is used throughout; the asynchronous behavior of the variants is untested.
- Fits against growth formulas in `derandomization_*_fits.csv` use only 3 or 4 `(n, w)` points with `w = n²`, so they cannot separate `log n` from `log w`; use the ratio tables instead.
