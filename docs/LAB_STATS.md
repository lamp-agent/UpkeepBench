# Lab statistics

The primary endpoint is **durable repair on persistent faults**. The independent
unit for inference is the workflow family. All seeds and all variants of a
workflow stay together. More checks, branches or seeds do not increase the
number of independent workflows.

## Input and reporting

Pass the evaluator's episode rows to `upkeepbench.lab.stats.summarize(rows)`.
Use `compare(left, right)` on two runs with the same IDs, task definitions,
budgets and evaluation protocol. The caller must check that the runs come
from the same version of the benchmark.

Each observed family must contain every observed seed and all six variants
exactly once per seed. IDs must be unique, including across seeds. Paired IDs
must refer to identical family, seed and variant labels. An invalid or
unfinished run stays in the data with `ok=false`. Omitting a complete family
or seed from both inputs cannot be detected from these rows alone. Verify
coverage against the planned cohort before analysis.

`n` counts episodes. `denominators` gives counts of families, seeds,
family-by-seed panels, episodes, persistent faults, controls and episodes
per variant. `family` reports within-workflow means. `macro` averages those
means with equal workflow weights. `variant` gives branch diagnostics
across the balanced panel. Rates run from 0 to 1.

| Metric | Numerator or measured value | Denominator within each workflow |
| --- | --- | --- |
| `durable` | Episodes with `passed=true` | All persistent faults |
| `replay`, `future`, `recurrence` | Protocol valid and the named phase passed | All persistent faults |
| `control_drift` | Final state changed | Both control variants across all seeds |
| `regression` | At least one protected check failed | All episodes |
| `joint` | Episodes with `passed=true` | All episodes |
| `all6` | Panels in which every variant passed | All seeds |
| `ok_rate` | Valid, completed runs | All episodes |
| `edits`, `steps`, `previews` | Total count for each resource | All episodes |

The persistent faults are memory, skill, binding and coupled. The controls
are transient and healthy. An episode passes only with a valid termination
and success on replay, future, protected and recurrence checks. A control
also requires an unchanged final state. The recurrence metric is a **pass**
rate, so higher is better. A phase can pass when a different phase fails.
Variant-level phase rates use all rows of that variant.

Drift and regression describe the final state, including failed runs. Even
after a protocol error, the evaluator must record actual changes and test
protected behavior. A failed protocol alone earns zero success credit but
does not imply damage. Lower drift and regression are better.

## Intervals and paired comparisons

`ci95` provides pointwise percentile intervals for each macro metric, or for
each paired difference under `compare`. Each of 5,000 draws samples as many
whole families as observed, uniformly with replacement. The implementation
sorts family names, uses a local random generator seeded with 20261212 and
takes nearest-rank quantiles at 2.5% and 97.5%. The comparison resamples
within-family differences so the pairing survives each draw.

`delta` always means **left minus right**. The single `p_value` tests the
primary endpoint. Under the null that exchanging the two policies within
any independent family leaves the joint distribution unchanged, flip the
sign of each family difference independently. Count both tails, including
ties at the observed absolute macro difference. A frequency table of
integer fault-success differences yields the exact distribution because
each family has the same denominator. Zero differences cancel out.

With a single family, the bootstrap interval collapses to the point
estimate and the two-sided p-value is 1. With fewer than six families
having a nonzero difference, even unanimous improvement cannot reach
0.05. Small, correlated or handpicked workflow sets warrant descriptive
interpretation. These intervals do not estimate variation across model
sampling runs or establish transfer to unseen production systems.
