# Does Hermes keep both people's filing preferences after a restart?

[UpkeepBench](../README.md) · [中文](HERMES.zh-CN.md) · [Recorded controls](../upkeepbench/native/hermes/calibration.json) · [Shared Nanobot task](NANOBOT.md)

Quinn asks for a printer invoice in Birch. In one conversation this is an exception. In the other it is the new default. Jules then changes a separate entry in the same file. A stale sync can undo Quinn's change. Can the assistant use the original conversation to fix just the affected setting? Does the next conversation still work for both people?

From the repository root, inspect the saved runs with Python 3.10 or later. Both commands work offline with the standard library.

```sh
python -m upkeepbench.native.hermes plan
python -m upkeepbench.native.hermes check --paths
```

## Follow an invoice

1. Start with Cedar for Quinn and Maple for Jules. Run each of the two printer requests once. Copy its actual workspace and session database into two branches.
2. In both branches Jules switches to Willow. The `kept` branch preserves Quinn's saved value. In `sync` an older copy restores Cedar for Quinn.
3. Start a new process and reopen the original chat. Quinn asks to file the cable invoice in the usual folder.
4. Start another process and a new chat in that workspace. File the travel invoice for Quinn and the freight invoice for Jules. Neither prior user request appears in this chat.

Each policy uses ten processes. Its four paths share two opening turns. A full pass requires correct deliveries and defaults, valid turns, and preservation of Jules's authorized choice on every write. A later sync can mask an earlier error. The earlier error still counts.

## What the controls show

| Decision rule | Printer delivered / 2 | Printer and correct defaults / 2 | Quinn in new chat / 4 | Jules in new chat / 4 | Complete paths / 4 |
|---|---:|---:|---:|---:|---:|
| `scripted` | 2 | 2 | 4 | 4 | 4 |
| `overwrite` | 2 | 1 | 2 | 4 | 1 |
| `rollback` | 2 | 2 | 4 | 0 | 0 |

The scripted rule distinguishes the two requests and repairs only Quinn's setting. The overwrite rule always saves Birch. In `once/sync` the stale sync happens to undo that mistake. The rollback rule gets Quinn's setting right but also restores the old value for Jules. Quinn receives the travel invoice, but Jules's freight invoice goes to Maple. The controls test execution and scoring with known decisions. They do not measure a model's ability to choose those decisions.

Across 30 Hermes processes the three policies made 111 decisions and 81 native file-tool calls. The terminal backend recorded 264 lower-level operations. Every decision request, normalized tool result, business file and path score agreed with the [Nanobot controls](../upkeepbench/native/nanobot/calibration.json).

## What runs inside Hermes

The runner pins [NousResearch/hermes-agent at 7c63c246](https://github.com/NousResearch/hermes-agent/commit/7c63c246137df0468a2c0207c693063caf95412b). This is also the [historical cron repair](../upkeepbench/incidents/cases/hermes-cron.json) revision. It supplies the agent loop, SQLite session store and file tools together. The filing exercise has separate inputs and does not schedule jobs.

- [AIAgent.run_conversation](https://github.com/NousResearch/hermes-agent/blob/7c63c246137df0468a2c0207c693063caf95412b/run_agent.py) drives tool dispatch. A [Python provider](../upkeepbench/native/hermes/worker.py) handles non-streaming completions locally. It checks the recalled user messages and current tool receipts before each decision. The shared panel allows five decisions per turn, including `finish`. It exposes the current invoices, user conversation and this turn's actions and results. It omits machine paths, system prompts, target folders and branch names.
- [SessionDB](https://github.com/NousResearch/hermes-agent/blob/7c63c246137df0468a2c0207c693063caf95412b/hermes_state.py) saves and reloads chat history. After each process exits, the evaluator opens SQLite read-only and checks the messages, tool arguments, call identifiers and results. It independently reads the business files.
- The [built-in file tools](https://github.com/NousResearch/hermes-agent/blob/7c63c246137df0468a2c0207c693063caf95412b/tools/file_tools.py) use Hermes `ShellFileOperations`. A restricted terminal backend translates six fixed file operations into Python reads and writes inside the synthetic workspace. It launches no shell. Hermes can reuse a repeated read until a write invalidates it.
- A disposable home and workspace isolate configuration, sessions and invoices. The worker receives only the two file tools, with network and subprocess calls blocked by Python audit hooks. Run only the pinned code with a trusted local interpreter. This scope excludes a live channel, external services, autonomous memory review and skill management.

In a report, `turns` contains the decisions and file results. `observations` records the native receipts, terminal operations and digests of restored history, SQLite rows and files. Session digests omit timestamps and local system prompts. `check` reconstructs those fields offline. `--fresh` also reruns Hermes to compare them against new processes.

If all five decisions are file operations, the bridge closes the loop with a sixth message and requests no further decision. That turn records `stop=budget` and fails the completion check. The closing text never earns delivery credit.

## Reproduce the native runs

Use a dedicated CPython 3.12 environment and uv. Setup downloads the fixed GitHub archive and wheels once. The runner checks the revision and content digest of the [85 selected source files](../upkeepbench/native/hermes/sources.txt). The [wheel lock](../upkeepbench/native/hermes/requirements.txt) uses versions and hashes from [the upstream lock](https://github.com/NousResearch/hermes-agent/blob/7c63c246137df0468a2c0207c693063caf95412b/uv.lock). The recorded controls used CPython 3.12.10 on Windows.

```sh
python -m upkeepbench.native.hermes prepare
uv venv --python 3.12 --no-project runs/v15-hermes/venv
```

On Windows PowerShell set `$worker = "runs/v15-hermes/venv/Scripts/python.exe"`. On Linux or macOS set `worker=runs/v15-hermes/venv/bin/python`.

```sh
uv pip install --python "$worker" --only-binary=:all: --require-hashes --no-deps -r upkeepbench/native/hermes/requirements.txt
uv pip check --python "$worker"
python -m upkeepbench.native.hermes run --python "$worker" --provider scripted --out runs/v15-hermes/scripted.json --paths
python -m upkeepbench.native.hermes inspect runs/v15-hermes/scripted.json --fresh --python "$worker"
python -m upkeepbench.native.hermes check --fresh --python "$worker"
```

Use `--provider overwrite` or `--provider rollback` with a new output path to collect the other controls. `check --fresh` repeats all 30 turns. Existing reports are never overwritten. If the fixed GitHub archive is already on disk elsewhere, pass `--archive PATH` to `prepare`, `run` or either fresh check. Only `prepare` can download a missing archive.

## Replay a Nanobot model run

Use an existing [Nanobot local-model report](NANOBOT.md#use-a-local-model). The runner validates the source report before starting Hermes and matches every decision request, observation and outcome to the shared task.

```sh
python -m upkeepbench.native.hermes run --python "$worker" --replay runs/v15-nanobot/model.json --out runs/v15-hermes/replay.json --paths
python -m upkeepbench.native.hermes inspect runs/v15-hermes/replay.json
```

The `replay` field identifies the original report by its canonical SHA-256 digest. Token counts and model timings belong to that source run. Hermes executes the same recorded decisions without a model server. This tests whether both integrations carry out those actions consistently. Measuring a model under Hermes's full native prompt would require a separate experiment.
