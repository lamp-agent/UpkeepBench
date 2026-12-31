# Filing invoices with OpenClaw’s agent loop

[UpkeepBench](../README.md) · [中文](OPENCLAW.zh-CN.md) · [Shared task](NANOBOT.md) · [Control records](../upkeepbench/native/openclaw/calibration.json) · [Source manifest](../upkeepbench/native/openclaw/sources.json)

Quinn asks for a printer invoice in Birch. In one conversation this is a one-time exception. In another it changes the default. Both first deliveries look right. A later order tests what survived a restart, an update from Jules and a possible stale copy of the settings.

The experiment replays the decisions from the [Nanobot filing panel](NANOBOT.md) through [OpenClaw’s agent loop](https://github.com/openclaw/openclaw/blob/dcfc3d72edac5a91743e8591ec6020678b62db1e/packages/agent-core/src/agent-loop.ts). It tests whether the same decisions produce the same files and visible history through a second implementation. It does not estimate how often a model would choose those decisions.

## Results

| Policy | Paired requests | File operations | First delivery / 2 | Correct next order for Jules / 4 | Complete paths / 4 |
|---|---:|---:|---:|---:|---:|
| `scripted` | 36 | 26 | 2 | 4 | 4 |
| `overwrite` | 36 | 26 | 2 | 4 | 1 |
| `rollback` | 39 | 29 | 2 | 0 | 0 |

Each policy runs in ten separate Node processes. Each opening branches into two copies of its actual workspace. Both receive Jules’s authorized update to Willow. One also receives an older setting for Quinn. The next process reopens the order conversation. The final process starts a new conversation in the same workspace and files invoices for both people.

All three policies deliver the first invoice. The overwrite policy incorrectly saves a one-time exception. A stale copy occasionally fixes its current setting, but that earlier error still counts. The rollback policy fixes Quinn’s setting while erasing Jules’s update. The four paths share two openings and should be interpreted as paired cases.

## Verify or repeat

From the repository root, Python 3.10 or later can verify the archived observations offline.

```sh
python -m upkeepbench.native.openclaw plan
python -m upkeepbench.native.openclaw check --paths
```

For a live replay use Node 26. The archived runs used Node 26.15.1 on Windows. Only `fetch` downloads source. It verifies 48 TypeScript files against the byte lengths and SHA-256 digests in the manifest. The manifest also records each Git blob ID. No npm install, model or running OpenClaw service is required.

```sh
python -m upkeepbench.native.openclaw fetch
python -m upkeepbench.native.openclaw check --fresh
python -m upkeepbench.native.openclaw run --provider scripted --out runs/v15-openclaw/control.json
python -m upkeepbench.native.openclaw inspect runs/v15-openclaw/control.json --paths
```

To reuse a single Nanobot report, including one previously collected from a local model, substitute its path below. The resulting report embeds that source log. Review its contents before sharing. Choose unused output paths.

```sh
python -m upkeepbench.native.openclaw replay runs/nanobot.json --out runs/v15-openclaw/paired.json
python -m upkeepbench.native.openclaw inspect runs/v15-openclaw/paired.json --fresh
```

## What the record establishes

- The [worker](../upkeepbench/native/openclaw/worker.mjs) runs `runAgentLoop`, the upstream `read` and `write` tools and the upstream write verification. It restores the selected session with `parseSessionEntries` and `buildSessionContext`. The harness appends the loop’s actual messages to a linear JSONL transcript and checks the saved tool calls, responses and business files after each turn.
- Before each decision the bridge rebuilds the shared provider request from the restored user messages, current invoices and actual tool results. Its digest must match the recorded request, including invoice order in the schema. A mismatch stops the replay. No model is queried. Repeated-call notices and writes that leave the bytes unchanged are recorded separately as one-based operation numbers.
- The [loader](../upkeepbench/native/openclaw/loader.mjs) uses a restricted source subset. It links the upstream entry normalizer from the session codec, supplies local UTF-8 file reads and limits validation to the filing actions. It substitutes sequential scheduling, plain-text handling and a scripted stream. The gateway, full session manager, plugin ecosystem, memory search, media, UI and live provider transports are outside this test.
- Each worker receives a private home, restricted file access and no network or subprocess permission. The harness uses synthetic workspaces and never connects to an installed OpenClaw profile. Offline verification reconstructs the expected observations. Only `--fresh`, `run` and `replay` execute the upstream code.
