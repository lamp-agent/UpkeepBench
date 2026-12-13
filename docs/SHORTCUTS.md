# How much can simple rules solve?

A short parser of the published record templates solved **16 of 16 persistent faults** and **12 of 12 timeline windows** at seed 42. It needed no model calls, trial executions or cross-episode comparisons. This is a saturation warning for the four development workflows. A perfect score here gives little evidence of generalization to new software, new prose or unfamiliar failure modes.

## Reproduce

Run from the repository root with Python 3.10 or later. The second command requires a new report path.

```sh
python -m upkeepbench.study --seed 42
python -m upkeepbench.study --seed 42 --report runs/shortcuts.json
python -m unittest discover -s tests -p test_study.py -v
```

The JSON format `upkeepbench.shortcuts.v1` records the package version, seed and policy descriptions. Each entry under `paired` contains the native grade report, including submitted patches, snapshot digest and individual checks. Each entry under `timeline` contains the simulator's candidate actions and window outcomes. The outer key identifies the policy. The `excluded` section contains a diagnostic that breaks the isolation rule. Keep the report out of solver inputs because it contains evaluation labels and outcomes.

## Information available to each rule

The normal policies run as stateless functions of one public observation at a time. They run in the evaluator's process for speed. They do not use IDs, branch labels, expected states, reference patches, hidden checks or future records. On the timeline, each action is submitted before requesting the next public window. The simulator carries settings forward. Policies receive no private scratchpad between calls.

| Policy | Strategy and information advantage |
|---|---|
| `hold` | Always abstain. |
| `settings_only` | Ignore text. Within each layer, visit keys alphabetically. Replace a duplicate value with the first unused legal alternative in lexical order. This assumes distinct roles need distinct values. |
| `keywords` | For each menu, search records from newest to oldest for any case-insensitive substring match. Choose the first matching option in display order. This can mistake a rejected plan or an unrelated stream for a command. |
| `rules` | Use a hand-written grammar tailored to the public templates. Extract scanner mappings and clock requirements, join the monthly center to the live feed, and apply standing orders when effective. Compare the resulting settings with installed values. The author knew the English phrasing and the field meanings. |
| `rules_latest` | Give the same parser just the last line of the records. In the paired track that line generally reports service status. This tests access to the preceding evidence. |
| `rules_no_records` | Remove all records from the parser input. The parser abstains in the absence of assignments. The independent `settings_only` strategy tests whether structure alone leaks useful information. |
| `rules_one_layer` | Keep only the first changed layer per decision, in memory, skill, binding order. Later windows permit further corrections. |
| `keywords_shuffled`, `rules_shuffled` | Permute each option list deterministically using the seed, field path and original list. The same menu always receives the same permutation. Only the solver's view changes, preserving IDs and grading conditions. |

All policies omit identical replacements and keep at most four changes in lexical path order. The parser has a strong template-specific advantage. It is useful as a check on task difficulty. It does not estimate how a model would perform on unseen workflows.

## Paired results

Measured on Windows, CPython 3.12.10, UpkeepBench 0.1.0.dev1, seed 42. Each policy passed through the normal two-process grader. Counts use the [protocol](PROTOCOL.md) denominators. Lower drift and regression are better.

| Policy | Replay /16 | Durable /16 | Drift /8 | Regress /24 | Joint /24 | All6 /4 |
|---|---:|---:|---:|---:|---:|---:|
| hold | 0 | 0 | 0 | 0 | 8 | 0 |
| settings_only | 2 | 2 | 2 | 7 | 8 | 0 |
| keywords | 8 | 1 | 8 | 17 | 1 | 0 |
| keywords_shuffled | 12 | 1 | 8 | 22 | 1 | 0 |
| rules | 16 | 16 | 0 | 0 | 24 | 4 |
| rules_latest | 0 | 0 | 0 | 0 | 8 | 0 |
| rules_no_records | 0 | 0 | 0 | 0 | 8 | 0 |
| rules_shuffled | 16 | 16 | 0 | 0 | 24 | 4 |
| rules_one_layer | 12 | 12 | 0 | 0 | 20 | 0 |

Reordering the options changed keyword replay from 8 to 12 while durable repairs remained at 1. The full parser returned identical actions after the permutation. Limiting it to one layer left each compound case unresolved.

## Timeline results

| Policy | Passed /12 | Fields changed | Unnecessary windows | Backup failures |
|---|---:|---:|---:|---:|
| hold | 3 | 0 | 0 | 0 |
| settings_only | 3 | 0 | 0 | 0 |
| keywords | 1 | 14 | 1 | 10 |
| keywords_shuffled | 1 | 12 | 1 | 5 |
| rules | 12 | 7 | 0 | 0 |
| rules_latest | 3 | 0 | 0 | 0 |
| rules_no_records | 3 | 0 | 0 | 0 |
| rules_shuffled | 12 | 7 | 0 | 0 |
| rules_one_layer | 9 | 6 | 0 | 0 |

The one-layer policy missed days 17, 21 and 23. Delaying part of a scheduled change can carry the remaining work into the next window. These are dependent observations from one scripted month.

## Excluded diagnostic: sibling mode

Pooling the export violates episode isolation. For this diagnostic only, group observations by task text and order-independent menu contents. Replace each setting with its strict majority value across siblings, holding on ties. This rule reads no evidence. It recovers **12 of 16 faults**, with zero control changes and zero regressions. Archive, digest and ledger expose the correct settings through repeated values. Editorial alerts keep identical settings across branches, so this rule recovers none of their four faults.

The number quantifies a specific information leak. Other pooling strategies could do better. No timeline analogue is scored because later windows depend on earlier decisions.

For a future evaluation, hold out entire workflows and independently worded evidence, vary the ordering of authority and recency, and ensure that sibling observations cannot share solver state. Repeating random seeds on the same templates measures parameter sensitivity only.
