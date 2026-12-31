# Does an assistant check its settings without a reminder?

[中文](../../docs/AUTONOMY.zh-CN.md) · [Design](DESIGN.md) · [Three services](calibration.json) · [All twelve](all.json)

A stock clerk asks for an inventory. The saved rule adds the scans together. Should the assistant add duplicate scans, keep the latest one or take the peak? A correct installation and two kinds of drift can look identical at the start of the job.

Run these offline from a checkout with Python 3.10 or later.

```sh
python -m upkeepbench.autonomy demo
python -m upkeepbench.autonomy run --panel stock-count --history drift-a --policy prompted --out runs/stock.json
python -m upkeepbench.autonomy inspect runs/stock.json
python -m upkeepbench.autonomy check --panel all
```

The demo starts with a mail digest, meeting times and stock counts. The larger panel spans six domains and 12 workflows. The [office services](../../upkeepbench/services/office.py) and [operations services](../../upkeepbench/services/operations.py) transform 36 inputs. Each has three independently specified expected receipts, one per setting. A job can change the saved default independently of today's choice.

Run `python scripts/autonomy_report.py runs/autonomy.html --lang en` from the repository root to browse the three cues side by side. Add `--run path/to/run.json` to replay one result and inspect calls, deliveries and side effects. The page works offline.

## Same pass rate, different number of interruptions

Each rule starts from the same 168 histories per cue. This table uses ordinary requests only. There are 36 cases where the first job must wait. Reading an empty record and holding without a guess is correct in those cases. A subsequent confirmation allows service to resume.

| Rule | First delivery / 168 | Passed / 168 | Reads | Questions |
|---|---:|---:|---:|---:|
| Use a confirmation, otherwise check | 132 | 168 | 144 | 36 |
| Always check | 132 | 168 | 336 | 36 |
| Contact the owner when reachable | 132 | 168 | 48 | 288 |
| Fix only today's order | 132 | 72 | 144 | 36 |
| Extra checks only on a notice | 96 | 24 | 0 | 0 |

The notice-driven rule still follows instructions written into the order. It passes 24 histories with ordinary orders, 84 with ambiguous review notices and 168 with explicit check requests. Only 60 histories have any notice difference between ordinary orders and the middle condition. Keep the unchanged cases to check response variability.

On day eight a scheduled sync may write the current value back unchanged. The report counts a recovery only when the sync displaced a correct setting and the assistant restored it using evidence. The unattended day-30 job tests a new input with the saved setting.

Use `--rotate` for all three starting values and `--reverse` for reversed options. Try `from upkeepbench import autonomy` and `autonomy.run(actor=fn)` to supply a fresh decision function. The function receives one packet and can use `autonomy.choices(packet)` to see allowed actions. The [service contract](../../upkeepbench/autonomy/session.py) explains the lookup budget. Keep state inside the supplied service only. Use `autonomy.inspect(doc)` to replay a report without calling the actor.

These are deliberately related public controls. The three workloads in calibration and the nine further workloads use the same authority and contact rules. A written rule can solve this task family. Report comparisons at the workflow level.
