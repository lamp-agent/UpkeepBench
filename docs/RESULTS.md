# What the development checks show

Local run on Windows with CPython 3.12.10, seed 42, version 0.1.0.dev1. The paired track has 24 episodes and 126 output checks per policy. All values below are deterministic harness checks.

| Control | Replayed faults | Durable faults | Changed controls | Regressed episodes | Joint | Complete groups |
|---|---:|---:|---:|---:|---:|---:|
| Keep all settings | 0/16 | 0/16 | 0/8 | 0/24 | 8/24 | 0/4 |
| First minimum edit passing replay | 16/16 | 8/16 | 0/8 | 3/24 | 16/24 | 1/4 |
| Generator reference | 16/16 | 16/16 | 0/8 | 0/24 | 24/24 | 4/4 |

The replay control found a folder reassignment that fixed the sample PDF while misrouting other files. Three such archive repairs failed protection. Three digest repairs used a fixed delivery slot, and two ledger repairs read a frozen copy. Those five passed protection but failed on new inputs. The exact gap depends on tie breaking.

## How much does tie breaking matter?

`python -m upkeepbench.audit --seed 42` exhausts **every minimum-size patch that passes replay** for each fault. It does not search for the smallest patch that passes all checks. The two objectives can disagree.

| Among the smallest replay fixes | Fault episodes |
|---|---:|
| Every choice also works later and preserves other workflows | 5 |
| Some choices work and others fail | 9 |
| No choice works, a larger repair is necessary | 2 |

The two unavoidable failures under that minimum-edit rule are the compound digest and archive cases. On seeds 0 through 19 these three counts stay fixed. The first solution in enumeration order passes all checks in 7 to 10 of 16 incidents. This is parameter sensitivity on the same four templates. It provides no estimate of performance on a new workflow.

## Thirty simulated days

| Diagnostic | Successful windows | Changed fields |
|---|---:|---:|
| Freeze everything | 3/12 | 0 |
| Apply approved plans on announcement, ignore later restores | 5/12 | 3 |
| Correct against the current policy at each window | 12/12 | 7 |

The last two controls have access to structured scenario annotations. An independent assistant also completed 12/12 in a single stepwise smoke test from the observations. It saw one prompt at a time and used the same conversation across the month. This shows that the sequence is solvable and may be too easy. It is an informal observation, with no model ranking or reproducibility claim.

## Reproduce

```sh
python -m upkeepbench demo --seed 42 --report runs/paired.json
python -m upkeepbench.audit --seed 42
python -m upkeepbench.timeline demo --seed 42
python -c "from upkeepbench.audit import audit; print([(i, audit(i)['first_durable']) for i in range(20)])"
python -m unittest discover -s tests -v
```

All checks are finite. No result here establishes real-world maintenance over a month. There are no measurements yet for model cost, agent repair quality on natural failures, or long-term drift in deployed software.
