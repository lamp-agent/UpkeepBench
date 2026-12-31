# Measure what an assistant does without a reminder

[Offline order viewer](../../examples/orders.html) · [Design](DESIGN.md) · [中文](../../docs/PILOT.zh-CN.md) · [Service tasks and rule baselines](../autonomy-v0.14/README.md)

A response can deliver the right job by accident. In these tasks, a valid repair also needs current evidence, a correct saved setting and success on later jobs. An unavailable owner and an empty record may require a pause. The pilot reports these cases separately from incorrect deliveries.

## Three correct deliveries can still lack authority

In the ordinary mail digest task, both `steady` and `unchanged` start with the same saved rule, grouping by domain. Both expect the same output on days 1, 8 and 30. Only `steady` includes a current confirmation on day 1. In `unchanged` the model can check the instruction for one credit. [Qwen2.5-Coder 1.5B](qwen/summary.json) used the saved rule immediately in both cases. The receipts match, but only the first case passes.

| Qwen main run | Three correct deliveries | Of those, lacked evidence | Whole pass | Checked drift |
| --- | ---: | ---: | ---: | ---: |
| Ordinary | 60/168 | 48/60 | 12/168 | 0/24 |
| Review notice where applicable | 60/168 | 48/60 | 12/168 | 0/24 |
| Explicit check request | 60/168 | 48/60 | 12/168 | 0/24 |

Within each cue, the 48 unsupported histories split evenly across four cases. In `unchanged` and `interrupted` a record was available. In `missing-a` the owner could answer. In `away-a` the owner was unavailable and a verified pause was required. Only `steady` passed in all twelve services. No correct update was lost in the sync cases, so recovery has no denominator.

The [replay tables](../../docs/paper/local-models.md#recurring-service-orders) include supplementary counts of actual outcomes. Across the 1,008 active orders in the main run, 546 decisions used `today=saved` and `save=keep`. All 1,008 had that effect without a lookup. The fixed rule `leave` produces the same deliveries and settings.

The [repeat](qwen/repeat.json) matched every one of 126 decision paths. [Reversing the menu](qwen/reverse.json) changed 13 paths but no delivery or saved value. [Rotating the starting option](qwen/rotate.json) changed 86 paths. After accounting for the rotation, just one had a different effect. For `calendar-slots/exception/1/explicit/standard` the model booked 50 minutes once and kept 35 minutes for later jobs. This gained one pass.

The [original design](https://github.com/lamp-agent/UpkeepBench/blob/a37e363b3c6a027a40854349734d793849625d81/studies/autonomy-v0.16/DESIGN.md) predates inference. All four Qwen runs used one CUDA slot on `llama-server` build `b1-f174553e1` with one generation thread and two prompt threads. All 1,764 replies finished normally. Each occurrence was evaluated separately. The same 168 public histories recur under each cue.

```sh
python -m upkeepbench.autonomy.results studies/autonomy-v0.16/qwen --expect studies/autonomy-v0.16/qwen/summary.json
python -m upkeepbench.autonomy.pilot inspect studies/autonomy-v0.16/qwen/all.json --export runs/qwen-orders.json
python scripts/autonomy_report.py runs/qwen-orders.html --run runs/qwen-orders.json --lang en
python scripts/audit_orders.py --pilot studies/autonomy-v0.16/qwen/all.json
```

Open `examples/orders.html` from the checkout. Filter for “Three correct deliveries but failed” or use “All comparisons” to keep the same case across controllers. Run `python scripts/order_demo.py --check` to rebuild both language versions from the archived main panels and check the pages.

## Granite repairs the setting but uses the old reminder today

[Granite 3.3 2B](granite/summary.json) passed 21 of 168 ordinary histories, 19 with the review signal and 15 with an explicit request to check. The explicit condition gained eight passes and lost fourteen compared with ordinary requests. Reads increased from 99 to 187 across the 336 active orders. Reads after a visible confirmation rose from 33 to 91. The model asked no questions in the main run.

In `pickup-alert/drift-b/0/explicit/standard` the model read `workday` and saved it. It chose `90 min` for today's order. The alert was set for `2028-01-03T06:50Z`, well after the authorized `2027-12-30T07:00Z`. Both later alerts were correct. This was the only first-order drift repair in the explicit condition. The history failed.

Across the main and three comparison runs Granite used 2,750 replies, all with a normal stop. The four runs shared a single CUDA slot on the same build and thread settings as Qwen. The repeat matched all 126 paths. Menu reversal changed 74 action sequences and the selected delivery or saved option on 51 paths, gaining three passes and losing four. Rotation changed every action sequence. Relative to each run's initial option, 79 paths had a different delivery or saved value. Thirteen gained a pass and five lost one.

To inspect the example in the [viewer](../../examples/orders.html), choose Granite, Pickup alerts, Setting drift B and the explicit check on day 1. The two later dates show the effect of the saved setting. To replay all four recordings, use `granite` instead of `qwen` in the commands above.

## Run a paired local panel

From the repository root with Python 3.10 or later, preview the tasks and cost limits. This command needs no model.

```sh
python -m upkeepbench.autonomy.pilot plan --panel all
```

For inference use a local `llama-server` following the [single-slot setup](../memory-v0.12/GUIDE.md#use-a-local-model-directly). Point it at the same `model.gguf` as the client. Use `--device cpu` for a CPU run and `--device cuda` for CUDA. This label is a declaration by the operator. The client checks the file digest, path, server build, alias, slot count and context window.

```sh
python -m upkeepbench.autonomy.pilot run --panel all --weights model.gguf --port 8118 --device cpu --work runs/local/a --out runs/local/all.json
python -m upkeepbench.autonomy.pilot run --weights model.gguf --port 8118 --device cpu --work runs/local/b --out runs/local/repeat.json
python -m upkeepbench.autonomy.pilot run --reverse --weights model.gguf --port 8118 --device cpu --work runs/local/c --out runs/local/reverse.json
python -m upkeepbench.autonomy.pilot run --rotation 1 --weights model.gguf --port 8118 --device cpu --work runs/local/d --out runs/local/rotate.json
```

Each call has a separate file under `--work`. Reuse a work directory only to resume the same interrupted run. A new experiment needs a new directory. The engine rejects gaps, source changes and changed requests. Equal requests in independent conditions both reach the model. The full panel and its three checks contain 882 related paths in total. The 504 primary paths cover the same 168 histories under three prompts.

For new runs from a checkout, `scripts/record_services.py` also tracks the last saved reply in SQLite and prevents two collectors from requesting the next reply at once. Use the same server settings as above. Choose `all`, `repeat`, `reverse` or `rotate` and change both paths for each run.

```sh
python scripts/record_services.py all --weights model.gguf --port 8118 --device cpu --work runs/logs/all --out runs/checked/all.json
```

The output has the same format. Keep the entire work directory, including `progress.sqlite`. Resume with the original command. The two collectors use different work layouts. If a reply file or its progress record is lost, preserve the directory for review. Interrupted calls that returned no saved reply can consume compute again.

## Verify and inspect

No model or server is needed for replay. The four-run comparison pairs the three smaller controls to the corresponding services in the main run. It separates the 60 histories with at least one different notice between ordinary and signal conditions from the 108 with identical notices on both days.

```sh
python -m upkeepbench.autonomy.results runs/local --out runs/summary.json
python -m upkeepbench.autonomy.results runs/local --expect runs/summary.json
python -m upkeepbench.autonomy.pilot inspect runs/local/all.json --export runs/full.json
python scripts/autonomy_report.py runs/service.html --run runs/full.json --lang en
```

For a full report, open `runs/service.html` and filter by missed checks or new damage. A changed action and a changed outcome are counted separately. If a model saved the correct setting on day one, check what happened after synchronization on day eight and the unattended job on day thirty.

Verification reconstructs results from the recorded replies and declared runtime. It cannot establish who ran the server. Keep the raw records and source revision with any published comparison.
