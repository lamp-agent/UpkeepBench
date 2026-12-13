# Evaluation protocol · development version 0.1.0.dev1

## Experimental unit

A paired group contains six branches from one workflow and parameter seed. Four branches have persistent faults in memory, procedure, service binding or a combination. The fifth has a one-time incident with no persistent fault. The sixth is healthy. The first five have the same reported symptom. Records and installed state supply the distinguishing evidence. In the editorial workflow, even the installed state is identical across branches.

Each observation presents the current configuration, dated or authoritative evidence and a finite menu of edits. The solver may abstain. A patch is an atomic mapping from up to four `layer.key` paths to permitted strings. An identical replacement has zero effective cost. Unknown values, duplicate keys, missing episodes and invalid JSON make the submission invalid. Every ID must match the seed and observation. No partial-submission ranking is defined.

The evaluator applies each patch to a copy, persists the resulting states as JSON, then starts two clean Python interpreters. One repeats the incident under normal service conditions. The other runs unseen-in-prompt requests and unaffected workflows on independent copies. Each probe compares the workflow's output with a known target. The grader never checks the submitted patch against the reference patch. The simulator itself and the evidence are immutable. Restart here means reloading structured state in fresh processes. No OS, third-party application or external agent is restarted.

## Scores

For one episode let R, F and P mean that every replay, future and protected check passed, respectively. Let C mean that the submitted settings differ from the starting settings. An episode passes if R, F and P hold and, for either control, C is false. The scorer first computes these quantities by workflow, then averages workflow means equally.

| CLI field | Population within each workflow | Calculation |
|---|---|---|
| Durable | Four persistent faults | Fraction passing the episode rule |
| Drift | Two controls | Fraction with a changed state |
| Regress | All six branches | Fraction failing at least one protected check |
| Joint | All six branches | Fraction passing the episode rule |
| All6 | One matched group | 1 if all six pass, 0 otherwise |
| Replay | Four persistent faults | Fraction passing R |
| Edits | All six branches | Mean number of changed fields |

Report Durable, Drift and Regress together. The strict All6 measure is diagnostic with only four groups. A no-change strategy passes both controls and can never repair a persistent fault in these fixtures. `replay` searches permitted patches by increasing field count and takes the first patch passing R, with sorted field names and generator option order. It has privileged replay access. `reference` has the generator's intended corrections. Neither is a competitive agent.

## Input and output

```sh
python -m upkeepbench export runs/kit --seed 42
python -m upkeepbench score runs/kit/submission.jsonl --seed 42 --report runs/results.json
python -m upkeepbench.audit --seed 42
```

The export is for inspection and offline integration. It includes `observations.jsonl` and a no-change submission template. Scores include per-check outputs, patch history and a snapshot SHA-256. IDs are reproducible identifiers, not a secrecy mechanism. Do not share one conversation across matched branches. Comparing sibling configurations can reveal correct values in three workflows without reading the evidence.

For ordinary solver trials prefer `python -m upkeepbench.run`. It launches one fresh process in a temporary working directory per request. Its default timeout is 60 seconds per call. No solver retry is performed. A malformed action, timeout or nonzero exit aborts the run. Log these failures separately. Record the solver revision, settings, prompt, runtime, seed and token budget. The runner is suitable only for trusted local adapters. A model connected to an external service may retain state outside the process.

## Sequential track

```sh
python -m upkeepbench.timeline step runs/actions.jsonl --seed 42
python -m upkeepbench.timeline score runs/actions.jsonl --seed 42
```

Start with an absent or empty log. Append one JSON action for the returned ID and request the next step. Run `score` after 12 actions. The step identifier depends on the full preceding action history. Out-of-order or incomplete submissions are rejected. The bundled runner automates this loop.

The simulator rebuilds the month from the ordered log. On each selected day it applies external configuration restores, reveals records up to that day and accepts a maintenance decision before deliveries. The target follows effective dates independently. The two alert streams process matching tickets, duplicates and near misses. A window passes only when both streams produce exactly the expected notifications. A later correction cannot erase a missed window. Report passing windows out of 12, whole-month success, backup failures, changed fields and changes when no correction was needed. There is no interpolation between sampled days. Do not average the timeline and paired scores.

## Reproducibility boundaries

All fixtures, controls and probes are public, synthetic and inspectable. Additional seeds rename resources and vary values. They do not create independent task families. The month is one scripted trajectory. A comparative study needs held-out workflow families, isolated agent contexts, more time courses, matched budgets, repeated runs and per-family uncertainty. The project has no official leaderboard.
