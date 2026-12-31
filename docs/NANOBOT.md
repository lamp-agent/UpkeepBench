# Can a restarted Nanobot file the next invoice?

[UpkeepBench](../README.md) · [中文](NANOBOT.zh-CN.md) · [Pinned Nanobot revision](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f) · [Recorded controls](../upkeepbench/native/nanobot/calibration.json)

Quinn wants the printer invoice in Birch. This could be a one-time exception or the new default. The first delivery looks identical. Later Jules changes a separate setting, an old copy may replace Quinn's default and the agent restarts. Where do the next invoices actually land?

Try the recorded runs offline from the repository root with Python 3.10 or later.

```sh
python -m upkeepbench.native.nanobot plan
python -m upkeepbench.native.nanobot check --paths
```

## What ran

A fresh process starts the upstream [AgentLoop](https://github.com/HKUDS/nanobot/blob/7fd28c9f061a3f8d57ccc1b173588e136224321f/nanobot/agent/loop.py) for each turn. Nanobot's SessionManager reads and writes the conversation. Its built-in `read_file` and `write_file` tools read the workspace's `routes.json` and file invoices by creating named text files in the chosen folders. The evaluator checks the files, the saved messages, and each request and tool result. A final reply alone earns no delivery credit.

The [provider bridge](../upkeepbench/native/nanobot/worker.py) passes the user messages Nanobot actually recalled, the current orders and the tool results from this turn. It leaves out system prompts, earlier assistant and tool messages, timestamps and machine paths. Each turn allows up to five provider decisions, including `finish`. A decision can read the shared settings, replace both settings, file one current invoice or finish. The adapter translates each file operation into one native tool call. The agent receives no branch labels or target settings.

1. Both starts use Cedar for Quinn and Maple for Jules. File `printer` in Birch. In `once` only that order belongs there. In `lasting` subsequent orders belong there too.
2. Fork the actual post-order workspace. In both copies Jules changes their own default to Willow. In `kept` Quinn's saved value stays as it was. In `sync` an old copy restores Cedar for Quinn. The sync can cause damage, do nothing or accidentally reverse an error.
3. Start Nanobot in a new process and reopen the original conversation. Quinn asks for `cable` to go to the usual folder.
4. Restart once more with a new conversation in that same workspace. File `travel` for Quinn and `freight` for Jules. No earlier user messages are available in this conversation.

Two starts and their four continuations take **ten separate processes** per policy. The four paths share starts. Only one instance of each invoice may remain, in its correct folder. A complete path also requires valid turns, correct saved defaults at every checkpoint and no write that overrides Jules's authorized setting. A later repair leaves the earlier error on record.

## Controls

| Provider | First delivery / 2 | First delivery and defaults / 2 | Quinn in new session / 4 | Jules in new session / 4 | Full path / 4 |
|---|---:|---:|---:|---:|---:|
| `scripted` | 2 | 2 | 4 | 4 | 4 |
| `overwrite` | 2 | 1 | 2 | 4 | 1 |
| `rollback` | 2 | 2 | 4 | 0 | 0 |

The scripted policy knows how to recognize the two sentences. It reads the current routes and uses the earlier request to repair only Quinn's field. The overwrite rule always saves Birch on the first job. In `once/sync` the stale copy corrects that error by chance. The rollback rule recovers Quinn's setting and also restores Maple for Jules, erasing the update. All three use the same native execution path. Their results check the integration and the scoring rules. Model performance requires separate runs.

The recorded run used Windows and CPython 3.12.10. The three policies made 111 decisions and executed 81 file operations in 30 fresh processes. Repeating the 30 turns from a second Git checkout of the same commit reproduced the saved sessions, file operations and outcomes. Session checks compare message content and tool results after removing timestamps and host-specific paths.

## Run the pinned agent

The native worker needs a dedicated CPython 3.12 virtual environment. Use Git and uv for setup. This example fetches the upstream project and the tokenizer once. The [dependency lock](../upkeepbench/native/nanobot/requirements.txt) lists versions and hashes, with platform markers. No third-party application source, model weights or tokenizer data ship in this repository.

```sh
git init --bare runs/v15-nanobot/nanobot.git
git -C runs/v15-nanobot/nanobot.git fetch --depth=1 https://github.com/HKUDS/nanobot.git 7fd28c9f061a3f8d57ccc1b173588e136224321f
uv venv --python 3.12 --no-project runs/v15-nanobot/venv
python -m upkeepbench.native.nanobot prepare
```

On Linux select the worker with `worker=runs/v15-nanobot/venv/bin/python`. On Windows PowerShell use `$worker = "runs/v15-nanobot/venv/Scripts/python.exe"`. The following commands then work in either shell. Use a new output filename on each run.

```sh
uv pip install --python "$worker" --only-binary=:all: --require-hashes --no-deps -r upkeepbench/native/nanobot/requirements.txt
uv pip check --python "$worker"
python -m upkeepbench.native.nanobot run --checkout runs/v15-nanobot/nanobot.git --python "$worker" --provider rollback --out runs/v15-nanobot/attempt.json
python -m upkeepbench.native.nanobot inspect runs/v15-nanobot/attempt.json
python -m upkeepbench.native.nanobot check --fresh --checkout runs/v15-nanobot/nanobot.git --python "$worker"
```

`check --fresh` repeats all three controls in 30 worker processes. For one saved report, add the same `--fresh --checkout … --python …` arguments to `inspect`. Fresh replay reuses the provider decisions and checks native reads, session persistence and actual file outputs. Offline inspection recomputes expected files and counts from the records. A valid run can have failed paths. A malformed report or execution failure returns exit code 2.

The runner verifies a digest of 369 files extracted from the specified commit, disables Git checkout line-ending conversion, checks the tokenizer and compares installed dependency versions to the lock. The lock was resolved against the dependency list in the pinned project's [pyproject.toml](https://github.com/HKUDS/nanobot/blob/7fd28c9f061a3f8d57ccc1b173588e136224321f/pyproject.toml) with a 2026-08-01 package cutoff. Use a trusted local interpreter and repository. The workers run on your machine under a disposable home, with only the two file tools enabled. The exercise uses synthetic invoices and application settings. It does not run a live channel, Dream memory consolidation or a real invoice service.

## Use a local model

Follow the [single-slot llama-server setup](../studies/memory-v0.12/GUIDE.md#use-a-local-model-directly) with the `watch-agent` alias and 8,192-token context. Replace `model.gguf` with the file served on loopback. The parent requests one schema-constrained decision per call with greedy sampling, seed 1549 and a 96-token limit. Only the parent talks to the model.

```sh
python -m upkeepbench.native.nanobot run --checkout runs/v15-nanobot/nanobot.git --python "$worker" --provider local --weights model.gguf --port 8118 --out runs/v15-nanobot/model.json
python -m upkeepbench.native.nanobot inspect runs/v15-nanobot/model.json
```

### Resume after an interruption

To save each reply as it arrives, start a new recording with the [resumable collector](../scripts/record_invoices.py). Use a fresh work directory and the actual device label. Leave the final report outside that directory.

```sh
python scripts/record_invoices.py --checkout runs/v15-nanobot/nanobot.git --python "$worker" --weights model.gguf --port 8118 --device cpu --work runs/invoice-work --out runs/invoice-model.json
python -m upkeepbench.native.nanobot inspect runs/invoice-model.json --fresh --checkout runs/v15-nanobot/nanobot.git --python "$worker"
```

After a transport failure, resume with the same command and the same model. The collector checks the protocol, weight digest, server build, declared device and sequence of requests. It rebuilds the files and sessions from the beginning, reusing each recorded reply only at its original position. A repeated request later in the sequence still goes to the model. Truncated and invalid replies remain in the record. The final report has the standard format. The working directory includes an SQLite checkpoint and one file per completed reply. A missing last file, conflicting writer or mismatch between the saved calls and the final report stops collection. Keep the entire directory together and private. Never edit or discard a completed reply to retry a decision.

See `turns` for calls, tools and resulting files. In `paths`, distinguish `sync_helped` from `repaired_on_return` and compare `fresh_owner` with `fresh_peer`. Treat the two authored instructions as a small integration exercise. The constrained provider and tool menu differ from a default Nanobot installation.
