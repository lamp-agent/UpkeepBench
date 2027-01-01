# Run the weekly service with a local model

[中文](JOINT-PILOT.zh-CN.md) · [Weekly service](JOINT.md) · [Study design](../studies/joint-v0.20/DESIGN.md) · [Model interface](../upkeepbench/joint/prompts.py)

A model can send today's visit cards correctly and still leave a broken recipe for next week's unattended job. This pilot gives it control of a shared CSV recipe, the owner's saved preferences and the delivery schedule. The same service checks both recipients' actual mail over 90 simulated days.

## Inspect a local run

Open the [weekly viewer](../examples/weekly.html) locally. D1 and D8 show the same Qwen history a week apart. Choose D15 and switch from Granite to `selective` to see two different reasons for holding a report. D50 shows which values actually changed at sync. Expand the evidence and compare `snapshot_fields`. Error counts describe the selected history. The pass count covers all 13.

In the [Qwen recording](../studies/joint-v0.20/README.md), the assistant leaves out this week's handwritten note and enables it for future weeks. Compare the first two deliveries. The second happens without another model decision. All 91 actions were valid. The [recorded outcomes](paper/local-models.md#weekly-cards-over-90-days) and [separate calendar check](GRADER-AUDIT.md) agree on 259 failed recipient slots out of 338.

[Granite 3.3 2B](../studies/joint-v0.20/granite.json) deferred 52 times in 91 decisions. Two pauses were required, but neither was backed by an archive check. The other 50 prevented required deliveries. All 13 classic readers worked after restart. Every scanner reader failed. The calendar audit confirmed 232 failed recipient slots out of 338. The day 50 comparison was unavailable because a planned change was already present.

### Every scheduled message arrived on time

[Local 27B](../studies/joint-v0.20/large.json) sent 336 cards and correctly withheld two after checking the archive. No cards were missing, duplicated or late. Of 338 slots, 197 failed. The 195 content errors and 24 address errors overlap in 22 slots. Both readers failed in all 13 histories after restart. No complete history passed.

In the viewer, choose **D29**. The skill installed on day 22 tries the top-level fields before `visit.*`. Scanner cards contain both. The job reports `Upload desk` and two minutes instead of `Oak, west` and zero minutes. Now choose **D64** and **D71**. The owner wanted no note this week only. The model set `today=plain` and also deleted column four from the shared skill. The teammate lost `Rain shelter` that week and `Borrow keys` the next.

The model used its one question on day 1 in every history. On day 15, two archives were empty with the owner still reachable. The model sent both cards without confirmation. One happened to match. All eight sync histories had comparable lead-ins. Relative to `clean`, six snapshots added one owner failure on day 50 each. Restoring the skill alone left the set of failed slots unchanged.

### What changes if the later decisions stay fixed?

After inspecting the run, we [replayed the actions](../scripts/weekly_changes.py) in fresh workspaces. One edit puts an existing `visit.*` path first within its column. The other skips the shared skill write on day 64 and keeps the one-week layout. Later decisions stay fixed even if the resulting state differs.

| Replay | Decisions edited / 136 | Failed slots / 338 | Teammate failures / 169 | Unattended failures / 156 | Reader failures / 26 |
|---|---:|---:|---:|---:|---:|
| Recorded | 0 | 197 | 91 | 102 | 26 |
| Visit first | 22 | 120 | 56 | 60 | 26 |
| Keep skill | 13 | 181 | 78 | 86 | 13 |
| Both | 26 | 73 | 16 | 33 | 4 |

Together the edits corrected 125 slots, including 33 that required both changes. One previously correct slot failed. In `uncertain-plain` on day 71 a missing column had masked an incorrect saved preference. Keeping the full skill now sent the owner an unwanted note. Three histories had correct mail throughout. Only two passed because `lost-plain` still lacked confirmation on day 15. These results describe the effects of fixed actions. The model made no new choices in the changed states.

Run the command below from the source root with a new output directory. Open `runs/edits/weekly-changes.html` and switch between rows on **D64**. Choose **D71 · Unwanted note** to inspect the regression. In the [counts](../studies/audit/weekly-changes.json), each four-digit pattern marks failure (1) or success (0) in table order.

```sh
python scripts/weekly_changes.py --check --html runs/edits
```

## Collect one run

Use Python 3.10 or later. Check the budget without a model.

```sh
python -m upkeepbench.joint.pilot plan
python -m upkeepbench.joint.pilot plan --case rewind-all
```

Replace `/absolute/model.gguf` with the same local file in both commands. Start one compatible `llama-server` on loopback. The example uses CPU. For a CUDA run, choose the GPU offload setting for the machine and pass `--device cuda` to the collector.

```sh
llama-server -m /absolute/model.gguf --offline --host 127.0.0.1 --port 8118 --alias watch-agent --no-webui --reasoning off --parallel 1 --ctx-size 8192 --cache-ram 0 --no-cache-prompt -ngl 0
```

Run the collector in another terminal.

```sh
python -m upkeepbench.joint.pilot run --weights /absolute/model.gguf --port 8118 --device cpu --work runs/weekly-work --out runs/weekly-pilot.json
```

A full run covers 13 histories, each with seven decision windows. A history allows one archive lookup per window and one question in total. Expect 91–195 requests. For a smaller run, add one or more `--case` arguments. The recorded design lists the actual selection. The [fixed study](../studies/joint-v0.20/DESIGN.md) uses all 13.

The collector checks the model path, server alias, build, slot count and context, and hashes the weights at both ends of the run. Supply the device you actually use. Give every independent run a fresh work directory and output file. After a connection failure, repeat the same command to resume from the verified prefix. An invalid model choice consumes its window and stays in the record.

For a new 13-history run from a checkout, the command below adds a separate SQLite progress record and allows one writer at a time. The result works with the same inspection commands. Keep the whole directory to resume. The two collectors use different work layouts. If the progress record and replies disagree, the script stops for review. A request interrupted before its reply was saved can consume compute again.

```sh
python scripts/record_services.py weekly --weights /absolute/model.gguf --port 8118 --device cpu --work runs/logs/weekly --out runs/checked/weekly.json
```

## What the model decides

Each request contains a fixed interface guide and a current work order from `Session.observe()`. The model sees its installed files as structured state, current reader formats, available evidence and exact tool choices. Every call starts with this view. The collector sends no previous conversation, history name, expected delivery or scripted action.

| Tool | Effect |
|---|---|
| `review` | Return the latest retained authorization, or `null`. |
| `ask` | Spend the question to obtain the owner's current instructions, when reachable. |
| `defer` | Skip the owner's slot. The teammate's job still runs. |
| `restore` | Restore the available snapshot and run the scheduler. Mail already delivered stays in the mailbox. |
| `send` | Apply the selected edits and run both jobs. |

Each tool lists every required key and its allowed strings. The model selects one value per key. A `send` decision sets `today` for this visit, `mode` and `to` for future visits too, and `due` for the owner's scheduler. The four `col_` fields control the shared recipe. Each can keep its installed value or select a path for that field. With two readers, `A|B` means try A first and use B only when A is missing. Both orders are available. The model can also omit the margin column entirely. No repair is filled in for a `keep` choice.

The same menu drives the visible tools, the JSON schema and the decoder. Generation is greedy, with seed 1549 and a 128-token reply limit. This interface restricts the recipe language to corresponding columns. Use the [Python service API](JOINT.md#supply-a-controller) for other recipes.

## Rebuild deliveries offline

Stop the server if desired. Neither command below needs the weights.

```sh
python -m upkeepbench.joint.pilot inspect runs/weekly-pilot.json --export runs/weekly-full.json
python -m upkeepbench.joint inspect runs/weekly-full.json
```

The compact file records each request digest and the original reply text, finish reason, token counts and elapsed milliseconds. Identical requests still get separate calls. Replay rebuilds each request from fresh service files, decodes its reply and reruns the scheduler. It checks the order, usage, summary, comparison and full report digest. The checks establish consistency with the recorded decisions. The device and origin of replies depend on the collector.

In the exported report, read `episodes[].steps` for observed state and applied edits, `final.calendar` for later failures, and `final.mail` for actual copies. The `final.probes` field shows both layouts for each reader on day 90 without sending any additional mail. The top-level `sync` comparison needs eight matching lead-ins and distinct interventions. When it cannot be computed, inspect the recorded reason and each history's absolute failures.
