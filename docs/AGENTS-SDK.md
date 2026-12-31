# Do the same filing decisions survive a change of runner?

[UpkeepBench](../README.md) · [中文](AGENTS-SDK.zh-CN.md) · [Nanobot exercise](NANOBOT.md) · [SDK observations](../upkeepbench/native/agents_sdk/calibration.json)

Quinn wants one printer invoice in Birch. That can be a one-time exception or a standing instruction. After a restart and a second person's update, a rollback can fix Quinn's default while silently sending Jules's next invoice to an old folder. We replayed the same controls through the OpenAI Agents SDK and checked the files and session records.

## Check the recorded sessions offline

Python 3.10 or newer and the standard library are enough to verify the bundle. No model or account is required.

```sh
python -m upkeepbench.native.agents_sdk plan
python -m upkeepbench.native.agents_sdk check --paths
```

| Control | SDK processes | File operations | New SQLite items | Complete paths |
|---|---:|---:|---:|---:|
| `scripted` | 10 | 26 | 72 | 4/4 |
| `overwrite` | 10 | 26 | 72 | 1/4 |
| `rollback` | 10 | 29 | 78 | 0/4 |

Each control starts with two orders. Each opening is copied into two branches. After Jules chooses Willow, one copy also reverts Quinn's default to Cedar. Each of these four workspaces resumes the original conversation and then starts a new conversation for independent orders. The ten processes share two starting points. New SQLite items count only appends, excluding records inherited by a branch.

Open `rollback.observations` in the [archive](../upkeepbench/native/agents_sdk/calibration.json). Compare `lasting/sync/resume` with `lasting/sync/fresh`. The `orders` history digest is unchanged when the new `next` conversation starts. Check `files` for `Maple/freight.txt`. Jules requested Willow. The earlier rollback had overwritten that setting. The strongest scripted rule preserves it.

## What is compared?

The [SDK worker](../upkeepbench/native/agents_sdk/worker.py) runs an [Agent and Runner](https://openai.github.io/openai-agents-python/running_agents/) in a new interpreter each turn. [SQLiteSession](https://openai.github.io/openai-agents-python/sessions/) saves messages on disk. A [custom Model](https://openai.github.io/openai-agents-python/ref/models/interface/) requests decisions from the parent process. Two application-defined [function tools](https://openai.github.io/openai-agents-python/tools/) read and write real files in the synthetic workspace. [Tracing](https://openai.github.io/openai-agents-python/tracing/) is disabled. The worker receives a disposable home and no API key. Its Python audit hook rejects outbound connections and subprocess launches.

- The [shared exercise](../upkeepbench/native/nanobot/panel.py) permits five decisions per turn including `finish`. A control regenerates the decisions and checks them against the saved Nanobot record. A model replay consumes the existing decisions without invoking a model. A malformed action or exhausted budget still fails that turn even if the SDK closes the conversation cleanly.
- At each decision the parent checks the user messages restored by the SDK and the latest tool output. It verifies the corresponding normalized request and the result of every file operation. The assistant's final text provides no delivery credit.
- After worker exit an independent reader opens SQLite and verifies the ordered user messages, tool calls and outputs, call IDs and closing message for every conversation. It also checks every business file. The report retains new rows, full logical history digests and file contents. Timestamps and physical database layout are excluded.

All 30 turns matched the corresponding Nanobot turns under this protocol. This is a check of execution and persistence with fixed decisions. Both adapters expose a narrow common view. The exercise cannot compare the native prompts, free-form tool discovery or general model quality of the two systems.

## Repeat with the actual SDK

From the repository root, install the [locked wheels](../upkeepbench/native/agents_sdk/requirements.txt) in a dedicated CPython 3.12 virtual environment. The [SDK version is 0.30.0](https://pypi.org/project/openai-agents/0.30.0/). Downloading dependencies requires package access once. The benchmark itself runs offline.

```sh
uv venv --python 3.12 --no-project runs/v15-sdk/venv
```

On Windows PowerShell, set `$worker = "runs/v15-sdk/venv/Scripts/python.exe"`. On Linux or macOS, use `worker=runs/v15-sdk/venv/bin/python`. Use a trusted interpreter and new paths for reports.

```sh
uv pip install --python "$worker" --only-binary=:all: --require-hashes --no-deps -r upkeepbench/native/agents_sdk/requirements.txt
uv pip check --python "$worker"
python -m upkeepbench.native.agents_sdk run --provider rollback --python "$worker" --out runs/sdk-rollback.json
python -m upkeepbench.native.agents_sdk inspect runs/sdk-rollback.json
python -m upkeepbench.native.agents_sdk check --fresh --python "$worker"
```

## Replay decisions from another Nanobot run

Use a single report from the [Nanobot run command](NANOBOT.md). The SDK runner verifies it before starting any worker.

```sh
python -m upkeepbench.native.agents_sdk replay runs/nanobot.json --python "$worker" --out runs/sdk-replay.json
python -m upkeepbench.native.agents_sdk inspect runs/sdk-replay.json --paths
```

The replay report includes its input report. Review that content before sharing. `inspect` recomputes observations and scores offline. Add `--fresh --python "$worker"` to repeat the SDK operations. A verified run can contain failed tasks. A mismatch, invalid report or failed worker returns exit code 2.
