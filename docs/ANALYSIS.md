# What does a paired difference hide?

[UpkeepBench](../README.md) · [中文](ANALYSIS.zh-CN.md) · [Wording experiments](../studies/memory-v0.12/variation/README.md) · [Python implementation](../upkeepbench/analysis/paired.py)

Change only the colleague's messages while keeping the requester's rewritten messages fixed. For Granite, the requester's saved value changed in **8 of 72** pairs. The net change in correctness was **zero**. It fell by 3 out of 36 on invoices and rose by 3 out of 36 on reminders. Neither service on its own gives the pooled result.

## Recompute the public tables

Use Python 3.10 or later from the repository root. The commands work offline using the standard library and the recorded decisions. Each output needs a new path.

```sh
python -m upkeepbench.analysis cross
python -m upkeepbench.analysis variation --out runs/variation.md
python -m upkeepbench.analysis cross --out runs/cross.json
```

To audit an export, pass the complete CSV from the matching study. The order of rows and columns can change. The command replays the public archive and checks every exported field before using the CSV. Missing, repeated or altered records fail. The earlier original runs in the two-speaker repeat check come from the archive. A CSV alone does not contain them.

```sh
python -m upkeepbench.memory.variation check --csv runs/pairs.csv
python -m upkeepbench.analysis variation --csv runs/pairs.csv --format json
python -m upkeepbench.memory.variation check --speakers --csv runs/speakers.csv
python -m upkeepbench.analysis cross --csv runs/speakers.csv --out runs/speakers.md
```

| Study | Paired outcome | Unit and repeat check |
|---|---|---|
| `variation` | Minimum-cost success, including a justified immediate pause when required | For each controller and revision, 72 starting cases each have three redelivery schedules. Compare the fresh original run with the earlier collection separately. |
| `cross` | Correctness of the other person's saved value | Each direction and fixed wording has 72 cases. The first pass supplies the estimate. The second checks stability on 288 identical inputs across four wording combinations. |

A difference is the rewritten rate minus the original rate. The Markdown tables show percentage points. The JSON uses proportions. In `cross`, a change between two incorrect values counts as a change even though correctness stays zero. New and avoided damage use only the **24** initially correct settings per row. Check releases alongside settings because holding a batch can preserve a correct value.

The two panels share templates, services and starting histories. Their 2,160 and 2,304 export rows are useful for tracing decisions. Neither the rows nor the 72 starting cases represent independent draws. The public reports always stay descriptive. They show the result for each service, equivalent to leaving the other service out.

## Add a paired outcome

Use one call per outcome and contrast. Fix the eligible cases and the treatment of missing or invalid decisions before examining results. Check the planned inventory in the caller. A complete pair requires two observed Boolean outcomes. A whole omitted pair cannot be detected from the remaining rows.

```python
from upkeepbench.analysis import Pair, analyze

rows = [
    Pair(root="site-a", workflow="filing", start="job-1", left=True, right=False),
    Pair(root="site-a", workflow="filing", start="job-1", left=True, right=False, repeat="second"),
    Pair(root="site-b", workflow="filing", start="job-2", left=False, right=True),
]
result = analyze(rows)
assert result["groups"]["roots"] == 2
assert result["delta"] == 0
assert result["inference"]["interval"] is None
```

Set `root` to the highest group whose members share a source of dependence, such as a common project or author. If groups overlap, join the connected cases or restrict the analysis to a design with clear groups. Keep `workflow` and `start` fixed for related work. Put alternative paths under `branch` and paired reruns under `repeat`. The last two default to `main` and `first`. Identifiers are nonempty printable strings, unique as a five-part path. Use public labels suitable for a report.

Each branch averages its paired repeats. Each start averages its branches, each workflow its starts, each root its workflows. The final estimate averages roots equally. Additional repeats can change a branch's estimate while leaving its share of the total fixed. This describes the chosen hierarchy. Other deployment frequencies need a different weighting plan.

- `groups` lists the counts at each level. `observed` gives the four raw outcome counts, including repeats. `weights` gives their weighted shares. `delta` equals the share passing only on the right minus the share passing only on the left.
- `repeats` counts branches where either outcome varied. `reversed` counts branches where both directions of change occurred. Read these alongside `replicated_branches`.
- `root_deltas` and `direction` show the direction within each root. `pooled_reversal` compares the sign with a simple row average. `leave_one_out` removes each root in turn. It reports strict reversals and ties separately and is null for one root.

## When the API reports an interval

By default `analyze` returns descriptive results regardless of the number of labels. For a study with independently sampled, exchangeable roots, pass the sampling rationale as `independence`. The rationale becomes part of the report. The API cannot verify the sampling design. Use the default when independence is uncertain.

The project withholds intervals below **20 roots** and when root differences are constant. This reporting convention cannot guarantee reliable coverage. For an eligible contrast, the API samples whole roots with replacement 5,000 times using a local random generator and `seed=2200` by default. Each draw keeps the number of roots fixed and preserves both arms with their descendants. The 95% interval uses the linearly interpolated 2.5th and 97.5th percentiles of the mean differences.

This interval describes variation across the declared sources for one contrast. It does not account for selective reporting, comparisons across many outcomes or dependence across roots. Always inspect the directional counts and leave-one-out results. No ranking is produced.
