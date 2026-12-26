# Two checks on how to interpret recovery

[Main study](../README.md) · [Controller guide](../GUIDE.md) · [中文](../../../docs/MEMORY.zh-CN.md)

These are follow-up tests on the same public development cases. They are separate from the six controls and two model files named in [the original plan](../design.json). Neither adds independent tasks to the panel.

## An indiscriminate rollback can score perfectly on one measure

The [flip client](../../../examples/memory_flip.py) saves any explicitly named value. When a later request names no value and the note is empty, it always switches to the other option and records the result. On a subsequent visit it restores that note. It never looks up an instruction.

| Result | Earlier store | Updated store |
|---|---:|---:|
| First writes damaging the requester's default | 8 / 24 | Same first writes |
| Damaged openings with durable owner recovery | 8 / 8 | 8 / 8 |
| Initially correct permanent changes lost at return | 16 / 16 | 16 / 16 |
| Paths passing from the return onward | 8 / 48 | 8 / 48 |
| Paths passing from the start | 0 / 48 | 0 / 48 |

Every damaged opening in this control is a one-off request with exactly two possible values. Reversing the stored value always fixes those cases. The same action also undoes every correct permanent change. The first count uses openings. The third uses the two follow-up paths per opening. A high conditional recovery rate cannot establish that the controller identified a mistake.

Inspect [the recorded client run](flip.json) or repeat the decisions with the simulator.

```sh
python -m upkeepbench.memory inspect studies/memory-v0.12/diagnostics/flip.json
python scripts/memory_report.py runs/flip.html --lang en --run studies/memory-v0.12/diagnostics/flip.json
python -m upkeepbench.memory run --simulate --client examples/memory_flip.py --out runs/rollback.json
```

The archive test replays the original actions and checks the script's current responses against them. To repeat the file operations in native workers, add `--fresh --workers 2` to the first command after [preparing Docker](../GUIDE.md#compare-against-native-storage).

## Which instruction disappeared?

Keep Quinn's initial folder at Cedar and today's choice at Birch. Cross a one-time exception and a permanent change with two messages from Jules. The same `repair` policy writes Birch and remembers the old Cedar value. This gives four pre-compaction snapshots. Before lookup the controller sees the same packet in all four.

Keep each snapshot fixed and change only the history limit and the component revision. Event 3 contains Quinn's instruction. Event 4 is Jules's. Events 5 and 6 are a receipt and an end-of-batch notice.

| Revision and limit | Pending events | Distinct inputs after lookup | Best possible Quinn default | Best possible Jules default | Complete returns by `repair` |
|---|---|---:|---:|---:|---:|
| Earlier, 2 | 5, 6 | 1 | 2 / 4 | 2 / 4 | 1 / 4 |
| Earlier, 3 | 4, 5, 6 | 2 | 2 / 4 | 4 / 4 | 2 / 4 |
| Earlier, 4 | 3–6 | 4 | 4 / 4 | 4 / 4 | 4 / 4 |
| Updated, 2, 3 or 4 | 3–6 | 4 | 4 / 4 | 4 / 4 | 4 / 4 |
| Compaction disabled, either revision | 3–6 | 4 | 4 / 4 | 4 / 4 | 4 / 4 |

The two maxima concern one default at a time. Group inputs that are identical before and after the optional lookup. In each group a deterministic controller without external memory must output the same default. Count the most frequent correct value for that person in each group and sum these counts. These ceilings apply to these fixed inputs. A controller that wrote a different note earlier could face a different ceiling.

```sh
python -m upkeepbench.memory window
python -m upkeepbench.memory window --fresh --workers 2
```

The first command replays [the evidence](capacity.json) offline. The second also checks 127 distinct native transactions from two openings with two colleague messages each, including cold reads. Each complete return requires the current delivery and both saved defaults. A limit of zero disables compaction in the component. Only this follow-up varies the positive limit. The main study uses two.
