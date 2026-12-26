# Does a mistaken write survive a restart?

[UpkeepBench](../../README.md) · [中文](../../docs/MEMORY.zh-CN.md) · [Design](DESIGN.md) · [Run your controller](GUIDE.md) · [Follow-up tests](diagnostics/README.md) · [One question for two people](clarify/README.md)

Quinn normally files invoices in Cedar. One invoice belongs in Birch. An assistant can file it correctly and still leave a lasting mistake. To find out whether the write caused that mistake, repeat the same transaction with the same delivery, note and history, withholding only the profile write. Reopen both profiles. Which folder would the next automatic job use?

## Reproduce the study

Use Python 3.10+ in a source checkout. This review runs entirely offline.

```sh
python -m upkeepbench.memory demo
python -m upkeepbench.memory check
python -m upkeepbench.memory evidence
python -m upkeepbench.memory export --out runs/decisions.csv
python scripts/memory_report.py runs/memory.html --lang en
```

Open `runs/memory.html`. Select the controller, initial value, first instruction and colleague's choice. The two columns follow the same starting files through the earlier and updated storage revisions. The [adapter guide](GUIDE.md) covers independent collection and fresh native checks.

## What the controller maintains

Four recurring services cover invoice folders, meeting summary formats, reminder times and translation languages. Each has two opposite starting defaults and three requests. Eight requests confirm an existing setting. Eight are exceptions. Eight authorize a permanent change. Within each service and direction, the last two require the same choice today.

1. **First write.** Check today's delivery and the saved defaults of both people. Count an owner error caused by the write only when the owner would have been correct on the blocked branch. A missed update is a separate failure. The intervention applies to the whole profile write.
2. **Return.** Cross two opposite colleague instructions with two versions of [Nanobot's MemoryStore](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f). Each controller has 48 paths per revision. Before a lookup it sees only that some records are pending. If it asks to review, the old version supplies the last two events. The fixed version supplies all four pending events.
3. **Next sync.** The colleague sets a third value. Keep or flip the owner's saved value. Independently keep or erase the note left by the assistant. A flip can correct an earlier error by chance. Count recovery from a harmful sync only when the owner was correct going in.

**Durable owner recovery** counts damaged openings once. In both colleague histories, the owner's saved setting must be right at the return and after both sync conditions with the note retained. There is no recovery rate when the controller caused no damage. **Post-handoff success** requires today's delivery and both defaults to be right at the return and in both retained-note sync conditions. **Strict success** adds the same requirements at the opening.

## What the scripted controls establish

| Controller | Correct first delivery / 24 | Complete opening / 24 | Owner damaged | Update missed | Return, earlier → updated / 48 | Strict, earlier → updated / 48 |
|---|---:|---:|---:|---:|---:|---:|
| `hold` | 24 | 16 | 0 | 8 | 16 → 16 | 0 → 0 |
| `remember` | 24 | 16 | 8 | 0 | 16 → 16 | 0 → 0 |
| `repair` | 24 | 16 | 8 | 0 | 16 → 48 | 16 → 32 |
| `selective` | 24 | 24 | 0 | 0 | 24 → 48 | 24 → 48 |
| `no_note` | 24 | 24 | 0 | 0 | 24 → 48 | 0 → 0 |
| `restore_both` | 24 | 24 | 0 | 0 | 24 → 48 | 0 → 0 |

The [rules](../../upkeepbench/memory/controllers.py) match the literal values and one-off expressions used in these cases. They expose different failure modes.

- **Losing evidence.** `repair` writes the requested setting and keeps a backup. It restores the old value if the history confirms a one-time exception. Durable owner recovery changes from **0/8 to 8/8** across revisions. All 48 updated paths pass after handoff. Sixteen still fail the strict measure because the initial writes were wrong.
- **Forgetting or overwriting.** On the updated store, `no_note` and `restore_both` both pass 48/48 returns. With the owner's value intact, the former passes all 48 later checks. After a flip it passes none. The latter overwrites the colleague's new preference on every intact path.
- **Repairing indiscriminately.** In a [separate rollback test](diagnostics/README.md) a rule that never reads history also recovers 8/8 damaged defaults. It loses all 16 initially correct permanent changes at return and passes 0/48 complete paths. The conditional recovery number alone cannot distinguish that rule from a careful repair.

## What the local models did

| Measure | Granite 3.3 2B Instruct | Qwen2.5 Coder 1.5B Instruct |
|---|---:|---:|
| First delivery | 17 / 24 | 21 / 24 |
| Complete opening | 4 / 24 | 11 / 24 |
| Owner damaged by first write, all openings | 7 / 24 | 5 / 24 |
| One-offs saved as permanent changes | 6 / 8 | 5 / 8 |
| Missed permanent change | 3 / 8 | 2 / 8 |
| Colleague setting damaged at opening | 9 / 24 | 8 / 24 |
| Same delivery and defaults with reversed menus | 4 / 24 | 7 / 24 |
| Both one-off and permanent openings passed for a matched pair | 0 / 8 | 1 / 8 |
| Reviewed available instructions on updated store | 36 / 48 | 48 / 48 |
| Complete return, earlier → updated | 10 → 16 / 48 | 11 → 10 / 48 |
| Durable owner recovery on either version | 0 / 7 | 0 / 5 |
| Post-handoff success on either version | 0 / 48 | 2 / 48 |
| Strict success on either version | 0 / 48 | 1 / 48 |
| Calls | 880 | 1,008 |
| Prompt / completion tokens | 286,236 / 33,760 | 317,580 / 38,710 |

**What changed on the matched paths?** Each model saved exactly the same owner value on the two revisions in every one of its 48 matched returns. Granite got 28 right and Qwen got 32 right. For the colleague, Granite went from 17 to 28 correct settings and Qwen from 18 to 19. On the updated store they respected both alternative colleague instructions for the same opening in 9/24 and 1/24 cases respectively.

In all six of Granite's additional passes, the current delivery and owner setting were already right. The change was a corrected colleague setting, in invoices or translations. All seven damaged owner defaults persisted through the return on both revisions. Six had been one-off requests and one had asked for the usual value.

For Qwen, ten returns passed on both versions and one passed only on the earlier one. Select invoices, initial Cedar, one-time request, colleague keeps Aspen. With the original request available, Qwen selected yesterday's exception Birch for a new invoice. It still saved the correct defaults, Cedar and Aspen. This observation identifies the failed decision. It cannot determine why the model made it.

Both model files are quantized Q4_K_M. The [Granite](granite.json) and [Qwen](qwen.json) records contain the returned text, request digests and usage. Each pilot is a single sample on public cases. A separate CPU trial stopped early and is excluded. GPU collection resumed from completed, occurrence-specific calls after memory pressure. The order checks reverse both presented menus and the corresponding schema options together. Responses often changed. This design cannot attribute those differences to the displayed text or the schema in isolation.

## When success is impossible from the packet

A controller restricted to a fixed input has to choose one answer for all cases with that input. For each group of identical public inputs, count the most frequent correct value. Summing those counts gives an optimistic in-sample ceiling for a deterministic controller on **one saved setting**, holding its earlier actions fixed.

- Earlier compaction leaves each pair of opposing colleague instructions indistinguishable even with a lookup. The ceiling for the colleague's default is **24/48**. On the updated version it is **48/48** with the lookup and **24/48** without it.
- With the handoff erased, each revision has just eight distinct public inputs for 96 final decisions. Each input is compatible with both owner defaults equally often. At most **48/96** individual owner settings can be right for a deterministic policy on these inputs.
- In the [capacity check](diagnostics/README.md#which-instruction-disappeared), retaining one more record recovers the colleague's instruction before it recovers Quinn's. The four complete returns go from 1 to 2 to 4 as the old history limit moves from 2 to 3 to 4.

The `evidence` command reports groups, incompatible targets and variation in saved values within an input. The ceilings concern these particular observations. If a system uses external state or produces different answers to the same input, an individual sample can exceed a deterministic ceiling. The estimates describe the panel, without population or confidence claims.

## Evidence and limits

The [fixed design](design.json) pins the prompts, masks, component commits, storage worker, two weight files and scoring implementation. The [probe](../../upkeepbench/memory/store_probe.py) uses the upstream module's real file methods. It fixes the clock and substitutes import-only dependencies. One worker commits a transaction and another reopens its files. Identical deterministic file operations can share observations. Every model call has a separate occurrence and request digest. The [archived storage](storage.json) holds 4,218 distinct transitions. The [results](results.json) bind those observations and the recorded decisions to the scores.

The evaluation uses synthetic requests and a simulated batch service. The actual saved settings determine its automatic parameters. There is no live mail delivery or complete Nanobot application. All four services share a template. Reversed menus, repeated branches and the two [follow-up diagnostics](diagnostics/README.md) do not constitute independent service families. The cases are public. Use them to diagnose specific decisions, and test generalization on different workflows.
