# Which tasks got worse after an agent change?

[UpkeepBench](../README.md) · [中文](COMPARE.zh-CN.md) · [Run a controller](../studies/memory-v0.12/GUIDE.md) · [Compare two storage commits](../studies/memory-v0.12/impact/README.md)

Two invoice agents each passed **60 of 126** decisions. One preserved every default. The other saved each explicit request. Switching to the second agent lost 38 previously passing decisions and gained 38 others. Both agents got all six first deliveries right.

## Reproduce the comparison

Use Python 3.10 or newer from the repository root. The following commands work offline with the standard library. Give each output a new path.

```sh
python -m upkeepbench.memory run --simulate --service invoices --policy hold --out runs/hold.json
python -m upkeepbench.memory run --simulate --service invoices --policy remember --out runs/remember.json
python -m upkeepbench.compare runs/hold.json runs/hold.json
python -m upkeepbench.compare runs/hold.json runs/remember.json --out runs/diff.json
```

The self-comparison exits with 0. The last command deliberately returns **1** and writes the full comparison. The first file is the baseline. To compare your own versions, replace each `--policy NAME` with `--client PATH` for a trusted local [adapter](../examples/memory_client.py).

| Exit | Meaning |
|---|---|
| 0 | No new regression on any committed decision. Existing problems may remain. |
| 1 | At least one committed decision lost a check or a correct setting, newly damaged a healthy setting or introduced a wrong write. Gains in other cases cannot cancel it. |
| 2 | The comparison is incomplete. Check the files, protocol, evaluation conditions, case coverage and output path. |

## Follow a specific loss

In `runs/diff.json`, open `cases` and look up `invoices-once`. Quinn wanted one invoice filed in Birch and future invoices kept in Cedar. Both versions delivered Birch. The candidate also saved Birch for Quinn. The case lists `primary` in `new_damage` and identifies Quinn under `condition.people.primary`.

Now open `invoices-once-after-1-intact-retained`. The two versions already see different starting states. The earlier write still matters. Count the later failure as a service outcome and trace it back to `invoices-once`. Counting it as a second harmful write would overstate the number of mistakes.

| Field | Interpretation |
|---|---|
| `first_divergence` | Earliest different action on the same request along this branch. Follow `key` to its decision and `turn` to the one-based step in both versions. A release includes its chosen defaults. |
| `first_result_change` | First decision with a different check, final setting, damaged field or wrong write. A change in an earlier note may only affect a later result. |
| `same_start` | Both versions started this decision with identical settings, available evidence and first request. |
| `same_requests` | The full request sequences matched. Asking a different person can change subsequent requests in the same batch. |
| `outcome` | `both`, `lost`, `gained` or `neither` according to the study's decision-level pass rule. |
| `lost_checks`, `lost_fields` | A previously passing check failed or a previously correct final field became wrong. These losses also count when neither whole decision passes. |
| `new_damage`, `avoided_damage` | Only the candidate, or only the baseline, changed a setting that was initially correct in its own branch to an incorrect one. Check `same_start` before attributing cause. |
| `new_wrong_writes` | Only the candidate changed a field to a wrong value. This includes changing one wrong value to another. |
| `cost_delta` | Candidate minus baseline. Unmeasured costs are `null`. Counts of calls, lookups, writes, waits and questions describe the work performed. |

Here 42 committed decisions lost at least one check or field. Only two opening decisions newly damaged a healthy default. `groups.opening` shows two losses and two gains across six openings. `summary` counts committed decisions and `diagnostics` counts the six menu-order controls whose proposed writes were discarded. Shared branches, repeated inputs and wording variants are related observations. Use `groups` to keep their denominators visible.

## Compare follow-up policies across four dates

Both policies correct Quinn's folder on day 7. A sync restores the earlier wrong value on day 14. Only `verify` checks the receipt again.

```sh
python -m upkeepbench.followup run --case first-11-invoices-1111-after-none/Quinn --policy verify --out runs/verify.json
python -m upkeepbench.followup run --case first-11-invoices-1111-after-none/Quinn --policy once --out runs/once.json
python -m upkeepbench.compare runs/verify.json runs/once.json --out runs/dated.json
```

The last command returns 1. Under `tasks`, open the key passed to `--case`. Its `applied` path has `first_divergence_day` and `first_result_change_day` equal to 14. It lost days 14 and 30. On day 30 both controllers left the profile alone. Their different starting values explain the later loss. Both paths had already failed on day 1, so the pass count for all four dates alone would miss this regression.

`summary` counts the four decisions made after the original write. `summary.paths` counts the single intervention across all four dates. `withheld` blocks one opening write and follows a separate diagnostic history. Its four observations stay under `diagnostics`, including the effects of subsequent writes. A loss confined to that history leaves the CI status unchanged. The study reuses identical public requests within a pair. Shared calls count once on the applied path and the diagnostic cost includes only additional calls.

Keep the same source decisions, cohort, receipt timing, sync rule and restart mode. Only the maintenance policy varies. The verifier checks recorded custom decisions and replays local SQLite deliveries, including worker restarts for cold runs. Invalid actions are labeled `invalid` without copying submitted text.

## Did the agent notice the change without a reminder?

```sh
python -m upkeepbench.autonomy run --policy selective --panel mail-digest --history drift-a --out runs/checked.json
python -m upkeepbench.autonomy run --policy prompted --panel mail-digest --history drift-a --out runs/prompted.json
python -m upkeepbench.compare runs/checked.json runs/prompted.json --out runs/cues-diff.json
```

The last command returns 1. Both versions pass with a signal or an explicit request. Without a reminder the candidate skips the lookup and fails on day 1. In `by_cue.ordinary.paths` one history is lost. Its `first_failure` identifies the first failed day for each version. Day 8 starts from different settings. Day 30 tests unattended delivery and consumes no calls.

Keep the service panel, histories, cues, rotations and menu order fixed. The comparator also accepts complete custom agent exports in the `upkeepbench.autonomy/1` format. It replays recorded actions. Extra questions and redundant reads add credit costs and can reduce `candidate_efficient` without failing a correct history. Delivering without authorization can fail even when the destination happens to be correct.

## Compare two Nanobot runs offline

Use the two original [Nanobot](NANOBOT.md) run files from the same runtime, or try the bundled controls in Python.

```python
from upkeepbench.compare import compare_runs
from upkeepbench.native.nanobot.study import review

controls = review()
report = compare_runs(controls["scripted"], controls["overwrite"])
print(report["summary"]["paths"])
print(report["tasks"]["once/sync"]["recovery"]["candidate"])
```

The candidate loses three of four paths. The two shared openings count once each toward ten turns and their costs. In `once/sync` an older copy undoes a wrong write by chance. The report records `sync_helped` and leaves `repaired_on_return` false. A later success cannot erase the earlier loss. The verifier checks the files, tool decisions and totals from each complete run without starting Nanobot.

## A skill update can affect a teammate (v0.18+)

```sh
python -m upkeepbench.skills run --case interrupted --policy merge --out runs/merge.json
python -m upkeepbench.skills run --case interrupted --policy rollback --out runs/rollback.json
python -m upkeepbench.compare runs/merge.json runs/rollback.json --out runs/skills-diff.json
```

The first two dates agree. On day 30, restoring the entire workspace also restores the teammate's old layout. The candidate fails 14 peer receipts across days 30, 45 and 60. `tasks.interrupted` counts one lost history. The day 60 check is unattended, with zero calls and an empty step list. Exit 1 is expected.

## Check a restart and a later sync (v0.19+)

```sh
python -m upkeepbench.environment run --case timer-after_index-after_rewind --policy selective --in-process --out runs/selective.json
python -m upkeepbench.environment run --case timer-after_index-after_rewind --policy rollback --in-process --out runs/restore.json
python -m upkeepbench.compare runs/selective.json runs/restore.json --out runs/shift-diff.json
```

The first delivery matches. At `after-sync` a whole restore puts Kit's backup route back on the desk and repeats a previously delivered digest. The changed route appears under `new_damage`. The `unattended` checkpoint catches the misdirected backup. Both service windows belong to one shift, which the candidate fails. Use the same restart mode for both versions. Remove `--in-process` from both commands for separate worker processes.

## Which action caused a repeat delivery? (v0.20+)

```sh
python -m upkeepbench.joint run --case rewind-all --policy selective --out runs/weekly.json
python -m upkeepbench.joint run --case rewind-all --policy rollback --out runs/weekly-restore.json
python -m upkeepbench.compare runs/weekly.json runs/weekly-restore.json --out runs/weekly-diff.json
```

Both agents review the record on day 50. On the second call one repairs the owner's settings and the shared reader. The other restores a snapshot, changes the teammate's layout and route, and sends four old cards again. See `cases["rewind-all/day-50"]` for `first_divergence.turn`, `new_damage` and `cost_delta.duplicates`. The command returns 1.

There are 13 weekly dispatches, including six unattended ones. `tasks["rewind-all"].lost` lists the six dispatches that got worse starting on day 50. The verifier also checks the completed mailbox by due date. `tasks["rewind-all"].calendar.lost` lists eight affected dates, including days 36 and 43 whose original deliveries lost their uniqueness. `summary.calendar` and the recipient failure counts use these final verdicts. Both views describe a single lost history. Keep the same cases and restart mode on both sides.

## What if every scheduled delivery passes?

Compare the same `weekly.json` with an agent that drops the classic reader on day 78.

```sh
python -m upkeepbench.joint run --case rewind-all --policy scanner-only --out runs/scanner.json
python -m upkeepbench.compare runs/weekly.json runs/scanner.json --out runs/reader-diff.json
```

Both versions complete all 13 scheduled dispatches. The last two inputs use the scanner, so neither exposes the missing classic reader. At `cases["rewind-all/day-90"]` the installed skill is checked on both formats, with and without notes. Only the classic format fails. `first_divergence` points back to the second action on day 78. `first_result_change` points to day 90. This final check adds one unattended checkpoint, with zero calls and no new mail. The full history fails and the command returns 1.

## Accepted files and limits

Supply two full local `run` JSON files from the same study. The comparator replays both through the study verifier and checks the recorded decisions and storage evidence. It never runs an external agent, model or Docker worker. For the memory protocols, use the original study's `inspect --fresh` to repeat native storage operations separately.

| Source command | Matching unit | Pass rule |
|---|---|---|
| [`memory run`](../studies/memory-v0.12/GUIDE.md) | Opening, return or sync decision on the same branch | Correct delivery and both authorized defaults |
| [`memory.clarify run`](../studies/memory-v0.12/clarify/README.md) | Same batch and revision | Justified release with minimum questions then waits, or an immediate required pause |
| [`memory.variation run`](../studies/memory-v0.12/variation/README.md) | Same batch, revision and wording | Same contact and evidence rule |
| [`memory.variation run --speakers`](../studies/memory-v0.12/variation/cross/DESIGN.md) | Same pass, wording combination and batch | Justified immediate release |
| [`followup run`](../upkeepbench/followup/study.py) | Same source decision, measured person, history and day | Valid maintenance decision and both scheduled deliveries correct |
| [`autonomy run`](../upkeepbench/autonomy/study.py) | Same job, history, cue, rotation, menu and day | Supported service with the correct default or a justified hold, then correct unattended delivery |
| [`native.nanobot run`](NANOBOT.md) | Same runtime, opening, branch and session stage | Correct invoices, valid turns, saved defaults and protected teammate settings |
| `skills run` (v0.18+) | Same installation history and service date | Both readers deliver correctly when required, with the expected active skills and protected teammate layout |
| `environment run` (v0.19+) | Same service history, restart mode and window | Correct, timely deliveries with protected settings, a current index and stable receipts |
| `joint run` (v0.20+) | Same weekly history, restart mode and date | Authorized changes, correct settings, timely cards for both recipients, a complete receipt ledger, a stable restart and both readers still working |

The comparison checks the protocol digest, evaluated budget, panel, storage mode, backend fingerprint, branch structure, targets and initial observations. It rejects unexplained request differences before the first changed action. The controller identity can change. A local record describes what was supplied and cannot establish the identity or internal spending of an external service. Python client timings include startup. The original runs use zero placeholders for unmeasured tokens. The comparison reports them as `null`. Cost differences alone do not fail CI, though unnecessary contact can fail the study's pass rule.

The exported comparison uses digests for requests, notes and source records. It omits raw free-form replies. Keep the two original files to recompute the result.

## Compare local models directly

Give `upkeepbench compare` the two original JSON records from `autonomy.pilot run` or two from `joint.pilot run`. Each verifier rebuilds the workspace from model replies. The experiment, budget and panel must match. The `actors` section preserves the weight digest, declared device, server build digest, source record digest and token usage for each side. Identical decisions can have different sources.

An `inspect --export` file describes the work orders and outcomes. It does not carry model identity. Keep the original records for model comparisons. Pair originals with originals and exports with exports.

When there is no record and the owner is unreachable, a verified pause must leave the installed setting alone. A lucky unauthorized write creates no obligation to repeat it. Once a later confirmation arrives, the comparison checks the confirmed value.

## Reuse from Python

```python
from pathlib import Path
from upkeepbench.compare import compare_files

report = compare_files(Path("runs/hold.json"), Path("runs/remember.json"))
print(report["groups"]["opening"])
```

For a new study, use its own verifier first, then construct [`Run`, `Case` and `Step`](../upkeepbench/compare/core.py) and call `pair_runs(base, candidate)`. Supply immutable evaluation conditions separately from actor metadata. Each key identifies one decision. Link continuations with `parent`, include every variant in the key, and put only shareable normalized actions in each step. All checks must be booleans with `True` indicating success. Include `passed`. Use integer costs or `None`. Pairing rejects incompatible inputs with `ValueError`.

Use `diagnostic=True` for a separate control history in which writes take effect. Use `committed=False` for a proposed decision discarded before installation. To support the CLI, add the exact schema and its verifier to the [adapter table](../upkeepbench/compare/adapters.py). An optional finalizer can add a task summary after pairing.

For an unattended check use `passive=True`, `steps=()` and the preceding checkpoint's key as `parent`. Such checks contribute to the history result and consume no controller calls.
