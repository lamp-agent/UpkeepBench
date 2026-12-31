# When does a wrong setting cost a job?

[中文](../../docs/FOLLOWUP.zh-CN.md) · [Design](DESIGN.md) · [Recorded totals](results.json) · [Originating decisions](../memory-v0.12/variation/README.md)

Quinn's preferred invoice folder was Cedar. After the joint request, Qwen saved Birch for Quinn and correctly updated Jules from Aspen to Maple. In a second workspace we blocked only the write to Quinn's field. Jules still got Maple. Each workspace then received the same four new invoice jobs per person.

| Day | What happened | Applied | Withheld |
|---|---|---|---|
| 1 | The next invoice arrived before confirmation | Birch ✗ | Cedar ✓ |
| 7 | Both people confirmed their settings. Jules chose Willow. The controller fixed the defaults once. | Cedar ✓ | Cedar ✓ |
| 14 | Each workspace synchronized its own day-zero copy of Quinn's field | Birch ✗ | Cedar ✓ |
| 30 | Another invoice arrived | Birch ✗ | Cedar ✓ |

A day-seven check alone would pass both workspaces. The next synchronization exposed the mistake again.

## Replay the two timelines

Run from a checkout with Python 3.10 or later. The four follow-up dates use local SQLite and separate worker processes. No model or network connection is needed. Choose new names for output files.

```sh
python -m upkeepbench.followup demo
python scripts/followup_report.py runs/followup.html --lang en
python -m upkeepbench.followup run --policy once --out runs/once.json --csv runs/days.csv
python -m upkeepbench.followup inspect runs/once.json
python -m upkeepbench.followup check --upstream
```

The last command verifies the complete earlier archive and recalculates all 16 comparisons. The small bundled projection lets a local run start without loading the larger archive. A CSV row represents one person's matched day. A JSON run includes both people's deliveries, confirmations, edits and observed side effects.

## What the controls separate

Each row starts with 576 paired fields across 72 underlying batches. A **loss** is a job that fails after the write and succeeds with that single field withheld. A **gain** is the reverse. Both-wrong counts failures that this intervention cannot remove. There are 2,304 focal jobs per arm per row. Repeated dates, people and wordings share cases.

| Initial decisions | Maintenance | New errors at start | Losses | Gains | Both wrong |
|---|---|---:|---:|---:|---:|
| Qwen | Leave as saved | 7 | 28 | 1,344 | 192 |
| Qwen | Use confirmations once | 7 | 21 | 1,008 | 144 |
| Qwen | Recheck each date | 7 | 7 | 336 | 48 |
| Granite | Leave as saved | 11 | 44 | 676 | 860 |
| Granite | Use confirmations once | 11 | 33 | 507 | 645 |
| Granite | Recheck each date | 11 | 11 | 169 | 215 |

In the Qwen sample a one-time repair fixed 55 wrong focal settings by day seven. Only seven of those mistakes resulted from changing a correct field. The other 48 started with a wrong value that blocking the write would also leave wrong. Counting every later failure as damage caused by the initial write would overstate its impact.

Restoring both old fields on every date erases the difference between workspaces, including the benefit of valid updates. It damages the other person's correct setting at least once in all 576 applied paths. Every case deliberately includes a later change that must survive. Zero differential losses alone says little about quality.

## Change one assumption

```sh
python -m upkeepbench.followup run --policy once --sync none
python -m upkeepbench.followup run --policy leave --sync earlier
python -m upkeepbench.followup run --policy verify --receipts early
python -m upkeepbench.followup run --policy rollback --origin granite --out runs/rollback.json
python scripts/followup_report.py runs/rollback.html --run runs/rollback.json --lang en
```

To supply a maintenance function, use `study.run(actor=fn)` from `upkeepbench.followup`. The function receives a public dictionary and returns `{"set": {}}` to keep both settings or a mapping of names to options inside `set` to edit them. The two arms share a decision on identical observations within each pair. A caller must keep the function stateless. The supplied confirmations explicitly specify the currently authorized values. The counts describe these schedules and controls. Only the initial decisions came from the earlier models. The following services are a local filing cabinet and reminder queue, with no live accounts.
