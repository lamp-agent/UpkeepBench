# One question for two people

[UpkeepBench](../../../README.md) · [中文](../../../docs/CLARIFY.zh-CN.md) · [Design](DESIGN.md) · [Original memory study](../README.md) · [Results](results.json)

Two invoices must be filed together. Quinn's printer invoice once went to Birch. Jules's courier invoice went to Maple. Both say those were exceptions. A sync may have overwritten either person's usual folder.

The assistant gets **one question for the entire batch**. If Quinn's standing instruction is on its way, it can wait for that copy and ask Jules. It can also ask Jules first. If no copy is due, either question leaves one person's choice unknown. The right action then is to hold the batch without interrupting anyone.

Try this example from the repository root, with Python 3.10 or later. These commands work offline.

```sh
python -m upkeepbench.memory.clarify demo
python -m upkeepbench.memory.clarify check
python scripts/clarify_report.py runs/clarify.html --lang en
python -m upkeepbench.memory.clarify export --out runs/batches.csv
```

Open `runs/clarify.html`. Keep both standing instructions first. Switch the scheduled copy between **Quinn**, **Jules** and **No copy**. Then select **Use last mention** and set the intended folders to Birch and Maple. On the earlier store the controller gets both right by guessing. The same selections are justified when both instructions survive.

## The same number of interruptions can buy different results

Each controller starts from the same 216 batches per storage revision. On the earlier version of [Nanobot's memory component](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f), 54 batches can go out immediately. Another 144 can be resolved within budget. The final 18 cannot. A complete delivery requires both correct settings and enough evidence to exclude all other pairs.

| Earlier version | Questions | Unnecessary | Waits | Justified releases / 198 | Avoidable pauses | Paused immediately / 18 required |
|---|---:|---:|---:|---:|---:|---:|
| [Sample client](../../../examples/clarify_client.py) | 108 | 36 | 0 | 162 | 36 | 18 |
| Ask as soon as a value is missing | 162 | 72 | 18 | 180 | 18 | 0 |
| Wait for useful copies first | 108 | 0 | 72 | 198 | 0 | 18 |

The client asks when exactly one instruction is missing. In 36 such cases a copy of that instruction was already due. In 36 *other* cases both were missing and a copy was due. The client paused there. Waiting first saves one question in the former cases and makes the latter solvable with one question. The number of questions stays the same. Waiting uses 72 additional rounds compared with the client. Here each wait is guaranteed to finish before the deadline.

These rules recognize the wording of two authored services. The [sample run](client.json) uses a separate Python process per call, 540 in total. Its 722 predicted file transactions are all present in the native archive. It is a separate comparison alongside six fixed policies and two model pilots.

## What changed when all four messages survived?

Both default values are available for all 216 updated batches. No question or wait is needed. The models can still misread the messages or leave the wrong setting in place.

| Single local run | Justified releases, earlier → updated | Correct guesses, earlier | Required immediate pauses, earlier | Questions, earlier → updated | Previously correct settings damaged, earlier → updated |
|---|---:|---:|---:|---:|---:|
| [Granite 3.3 2B Instruct](granite.json) | 26/198 → 86/216 | 31 | 0/18 | 35 → 41 | 18/144 → 13/144 |
| [Qwen2.5 Coder 1.5B Instruct](qwen.json) | 54/198 → 195/216 | 41 | 0/18 | 3 → 0 | 53/144 → 1/144 |

Neither model waited. Both released all 18 impossible batches. Granite earned 73 new justified releases and lost 13 earlier ones. Qwen gained 141 and lost none. The 95 earlier batches where Qwen installed both correct defaults include 41 guesses. These counts describe two small quantized models, one sample per occurrence on public tasks.

**Field changes and released batches use different units.** The rule that uses the last value mentioned got 96 batches right on each version. On the earlier version, it changed 216 fields whose values were still unknown. Of those, 72 happened to be right. On the updated version it changed zero unknown fields, yet wrote 144 values contrary to explicit instructions. The CSV splits `unsupported_changes` from `contradicted_changes`. A wrong release can also leave an already wrong field untouched.

## What makes a release possible?

The [solver](../../../upkeepbench/memory/clarify/bounds.py) enumerates every pair of settings consistent with the same public input, then partitions that set by what each question or copy would reveal. Releasing requires exactly one remaining pair and installing it correctly. The solver prioritizes guaranteed completion, then fewer questions, then fewer waits. An early mistake cannot turn a solvable batch into a necessary pause. Invalid actions earn no pause credit.

Each version crosses two services, nine target pairs, four message orders and three schedules. There are 96 different earlier inputs. Only 42 repeat across different target pairs. Neither model varied its initial action within those 42 groups. All 216 later inputs are unique, so they cannot test repeatability. The combinations are related. Counts do not estimate real-world prevalence. The bound of 204 correct pairs on the earlier version allows guesses under equal weighting and a common policy for identical observations. Only 198 can be established from evidence.

## Run an adapter or verify storage

```sh
python -m upkeepbench.memory.clarify run --client examples/clarify_client.py --out runs/mine.json
python -m upkeepbench.memory.clarify inspect runs/mine.json
python scripts/clarify_report.py runs/mine.html --run runs/mine.json --lang en
python -m upkeepbench.memory.clarify export --run runs/mine.json --out runs/mine.csv
```

Use new paths for outputs. Each call runs trusted Python code on your host in a fresh working directory. Read one UTF-8 JSON object with `instructions`, `observation` and `schema` on standard input. Return one action on standard output, up to 8 KiB within 240 seconds. See the [wire format](../../../upkeepbench/memory/clarify/protocol.py). To try a built-in rule, replace `--client examples/clarify_client.py` with `--policy wait_first`.

For a GGUF, follow the [server setup and model links](../GUIDE.md#use-a-local-model-directly) and use `--weights model.gguf --port 8118 --work runs/my-work` instead of `--client …`. This follow-up uses a 112-token response limit and seed 3833. The two runs used 508 and 435 calls respectively. Each call is tied to its occurrence, turn and exact request. Reuse a work directory only to resume the same collection.

Collection uses the file simulator. The [published observations](storage.json) bind those decisions to the five files, native reads and cold restarts of the two actual storage revisions. `check` verifies the 1,705 distinct transactions offline and scores 3,456 controller-batches. To repeat the storage operations, first [prepare the Linux amd64 image and pinned Nanobot sources](../GUIDE.md) and run either command below.

```sh
python -m upkeepbench.memory.clarify check --fresh --workers 3
python -m upkeepbench.memory.clarify inspect runs/mine.json --fresh --workers 3
```

Fresh verification starts short-lived Docker workers and reuses the recorded controller decisions. It does not invoke the models. Services and replies are simulated. The results describe one storage component under two revisions, with truthful users, guaranteed scheduled copies and no risk to real accounts.
