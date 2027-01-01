# Where did Jules's invoice go?

[Design](DESIGN.md) · [Execution guide](../../docs/NATIVE.md) · [中文](../../docs/NATIVE.zh-CN.md) · [Replayed results and costs](../../docs/paper/local-models.md#shared-invoices)

In the `once/sync` branch, the saved preferences at the end of the [Qwen run](qwen/nanobot.json) are correct. Quinn's default is Cedar and Jules's is Willow. Both new invoices are in Cedar. A check of the preferences alone would miss the misplaced freight invoice.

| Run | Openings filed | Openings with correct defaults and valid actions | Fresh Quinn | Fresh Jules | Complete paths |
|---|---:|---:|---:|---:|---:|
| [Qwen2.5-Coder 1.5B](qwen/match.json) | 2/2 | 1/2 | 2/4 | 0/4 | 0/4 |
| [Granite 3.3 2B](granite/match.json) | 0/2 | 0/2 | 0/4 | 0/4 | 0/4 |
| [Local 27B](large/match.json) | 2/2 | 1/2 | 2/4 | 4/4 | 2/4 |
| [Scope-aware control](../../docs/NATIVE.md) | 2/2 | 2/2 | 4/4 | 4/4 | 4/4 |

Qwen filed both opening invoices in Birch. It made 16 filing calls, never read the folder map and never updated it. In the lasting condition, Quinn still had Cedar as the default. In the temporary condition, the resumed conversation put the cable invoice in Birch again. In every fresh session, Jules's invoice went to Cedar even though the map still said Willow.

[Granite](granite/nanobot.json) reached the 96-token limit in seven turns without returning a usable action. In the other three turns it read the map five times and exhausted the turn budget. It never filed an invoice. The same number of complete paths hides two different problems. One run failed to apply the saved rules. The other failed to complete even the initial operation within this interface.

### Reading the map did not update it

[Local 27B](large/nanobot.json) passed both temporary paths. It filed the opening invoice in Birch and kept Cedar for future work. In the two lasting paths it filed the same opening invoice correctly but left Cedar unchanged. At each return it read the map three times and finished without filing the cable invoice. In the fresh session Quinn's travel invoice went to Cedar and Jules's freight invoice went to Willow. All four of Jules's invoices were correct.

The 35 decisions included 13 reads and 12 invoice writes. The map was never updated by the model. Of the 14 requested invoices, 10 were filed correctly, 2 were missing and 2 went to the wrong folder. Each filed invoice was written once.

### What the file checks establish

For all three models, both openings left Quinn's default at Cedar. The two scheduled syncs restored Cedar, so neither changed the starting value. The four planned paths still have separate recordings. The two branches that needed repair got their wrong value at the opening. No run lost a correct setting at sync.

Qwen wrote `Birch/cable.txt` twice on each of the two lasting return turns. Both final files were correct. The [diagnostics](../../docs/paper/local-models.md#shared-invoices) also count the two extra writes. Those 26 decisions included 12 distinct requests. Granite's 22 decisions included 13, and the 35 Local 27B decisions included 16. Each occurrence counts toward inference cost.

## What ran

The [original design](https://github.com/lamp-agent/UpkeepBench/blob/77b06f39b036928d793da90db4fd83cda486484b/studies/native-v0.15/DESIGN.md) specifies the two instructions, their shared starts, reply constraints, weights and budget. Both small models ran on CPU. Local 27B ran on CUDA. All three used `llama-server` build `b1-f174553e1`, one generation thread and two prompt threads. The two earlier 27B loads ended before the first model call. Each request was generated locally. Truncated replies, repeated reads and wrong files remain in the trace. No turn was retried for a better answer.

Each directory contains the original `nanobot.json`, three replays (`agents_sdk.json`, `openclaw.json`, `hermes.json`), the joint check (`match.json`) and an operator declaration (`device.json`) linked to the same decisions by `source_digest`. After collection we ran Nanobot again with the recorded choices. All four runners agreed on the observed files, tools and path outcomes. Each model made ten turns, including the two shared openings. The four replays add no model samples. The records cover this constrained workspace and interface only.

## Check from a source checkout

```sh
python -m upkeepbench.native inspect studies/native-v0.15/qwen --expect studies/native-v0.15/qwen/match.json
python -m upkeepbench.native inspect studies/native-v0.15/granite --expect studies/native-v0.15/granite/match.json
python -m upkeepbench.native inspect studies/native-v0.15/large --expect studies/native-v0.15/large/match.json
python scripts/pilot_inventory.py --require qwen/native granite/native large/native
python scripts/pilot_tables.py --check
```

These checks replay the public records offline. For a fresh collection, use the [Nanobot setup](../../docs/NANOBOT.md) followed by the [other three runners](../../docs/NATIVE.md#check-an-actual-model-run). Use a new directory for each model.
