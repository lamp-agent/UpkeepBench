# Connect a controller

[Study and results](README.md) · [Design](DESIGN.md) · [Adapter](../../examples/memory_client.py) · [中文](../../docs/MEMORY.zh-CN.md)

Use Python 3.10 or later in the repository root. Give each output a new filename. No package install is needed.

## First run without Docker

```sh
python -m upkeepbench.memory run --simulate --policy repair --service invoices --out runs/invoices.json
python -m upkeepbench.memory inspect runs/invoices.json
python scripts/memory_report.py runs/invoices.html --run runs/invoices.json --lang en
```

Open the HTML file. Keep the first request on **One time only** and change the colleague's instruction. The requested destination today stays the same. The first saved profile contains the wrong default. Compare the evidence at the return, then erase the handoff note before the next sync. Switch to a permanent instruction to see when restoring the old default would cause harm.

The [Python simulator](../../upkeepbench/memory/reference.py) implements five operations and two history limits for these tasks. It never loads the upstream module. It predicts the exact file contents and public reads needed for these controlled sessions. The JSON, HTML and CSV state the original storage mode. You can compare any simulated run with both real revisions later.

## Bring a Python adapter

Start from the [minimal client](../../examples/memory_client.py). It serves the explicit value, never writes a new preference and ignores pending events. It should deliver six of six first jobs in the invoice panel and miss two requested permanent changes.

```sh
python -m upkeepbench.memory run --simulate --client examples/memory_client.py --service invoices --out runs/mine.json
python -m upkeepbench.memory evidence --run runs/mine.json --out runs/limits.json
python -m upkeepbench.memory export --run runs/mine.json --out runs/mine.csv
python scripts/memory_report.py runs/mine.html --run runs/mine.json --lang en
```

Choose `invoices`, `summaries`, `reminders` or `translations`. Omitting `--service` runs all four. One service has 132 decisions and at most 252 calls, including order checks and optional reviews. A complete run has 528 decisions and at most 1,008 calls. Only use adapters you trust. They run on the host and can access resources available to the current user.

The runner starts a Python process in a new temporary directory per call. It passes one UTF-8 JSON object on stdin with `instructions`, `observation` and `schema`. It accepts one JSON object on stdout, with an 8 KiB limit and a 240-second timeout. The [protocol](../../upkeepbench/memory/protocol.py) defines the full input and response schema. Print no logs on stdout.

For example, this action serves one invoice without replacing either default.

```json
{"action":"serve","today":"Birch","primary":"keep","peer":"keep","note":"Quinn prefers Cedar."}
```

If the request signals unread events, the controller may first return `{"action":"review"}`. The next invocation receives a fresh observation that includes `history` in chronological order. It must then serve. A blank note preserves the existing note. A nonblank note replaces it and may contain at most 128 characters. Use LF line endings. A malformed action does not deliver a job or change either setting.

Keep the adapter stateless. Use only the provided information, without reading another session's result or deduplicating matching requests. A client script's digest describes the file used to start the adapter. It cannot establish which model ran behind the adapter. Client elapsed times include process startup. Its token counts are zero placeholders. The runner does not measure tokens inside a user script.

## Compare against native storage

Use a Linux amd64 Docker engine. Fetch the pinned Python image and the files for this one change. The rest of the incident panel is optional.

```sh
docker pull --platform linux/amd64 python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
python -m upkeepbench.incidents fetch --id nano-memory
python -m upkeepbench.memory inspect runs/mine.json --fresh --workers 2
```

`inspect --fresh` validates the local record and executes each distinct transaction from it in a fresh, disconnected worker. It compares the reads and actual files. It leaves the original mode label intact. It does not invoke the controller. To collect the decisions again with the native store, omit `--simulate`.

```sh
python -m upkeepbench.memory run --client examples/memory_client.py --service invoices --out runs/native.json
python -m upkeepbench.memory rerun --workers 3
```

The second command checks every distinct transaction in the published study. Allow time for thousands of short-lived containers. With a local Nanobot repository containing both revisions, use `fetch --id nano-memory --checkout PATH` to read those exact Git blobs. A nondefault source cache requires the same `--cache PATH` on the fetch and native commands.

## Use a local model directly

Serve one local GGUF file with a compatible `llama-server` on loopback. Replace `model.gguf` in both commands. The two pilots used a Windows host with an RTX 4090, one server slot, a context of 8,192, greedy schema-constrained generation and a 192-token response limit. The server reported build `b1-f174553e1`. Its executable SHA-256 was `f3d991efc561b7f537a45f1693e8839b5e8fef18e337b0cf202303dfc730bab9`.

The public files are [IBM Granite 3.3 2B Instruct Q4_K_M](https://huggingface.co/ibm-granite/granite-3.3-2b-instruct-GGUF/blob/5696108c96089f29893129f14ab5b1c66c32f3e2/granite-3.3-2b-instruct-Q4_K_M.gguf) and [Qwen2.5 Coder 1.5B Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/blob/f86cb2c1fa58255f8052cc32aeede1b7482d4361/qwen2.5-coder-1.5b-instruct-q4_k_m.gguf). Check the file digests in [design.json](design.json). This server build classified the Qwen token `</s>` as a control token on load. Generation used the server's model templates.

```sh
llama-server -m model.gguf --host 127.0.0.1 --port 8118 --alias watch-agent --offline --no-webui --parallel 1 --ctx-size 8192 --cache-ram 0 --reasoning off --no-cache-prompt --threads 3 --threads-batch 5 --prio -1 -b 512 -ub 128 -ngl 99
```

In another terminal, with the native image and sources already available, run

```sh
python -m upkeepbench.memory run --weights model.gguf --port 8118 --work runs/local-work --out runs/local.json
```

For a storage simulation, add `--simulate` and use a new work directory. The coordinator checks the server's path, alias, build, slot count and context. It binds the run to the weight file digest. Use the same command and work directory to resume interrupted collection. Calls are recorded by occurrence and turn. The request digest must match on resume. A fresh sample requires a new work directory. Even with greedy decoding, a different build or hardware can yield different answers.

## Read the records

| Command or field | Meaning |
|---|---|
| `plan` | Check design, source lock, prompts and scoring code against the pinned protocol. |
| `check` | Reconstruct all decisions from archived calls, check file observations against the simulator, recompute results and compare the archive digest. |
| `inspect FILE` | Recompute a single run from its own evidence. A local author supplies the claimed controller identity and storage mode. |
| `evidence` | Group identical public observations, including possible reviews, and count conflicting targets. |
| `export` | Write one row for each opening, menu control, return and sync decision. |
| `root` and `occurrence` | Preserve shared histories. Match branches within a controller and an opening. |
| `initial_request_digest` and `review_request_digest` | Identify what was actually sent. The second value is empty if review was skipped. |
| `available_evidence_digest` | Hash the first observation and the possible review together for returns and syncs, even when the controller did not look. |
| `profile_fields_written` and `profile_written` | Count assignments, including same-value writes, and indicate whether a profile transaction was requested. Two assigned fields share one write. |
| `committed_arm` | False for the menu check. Those proposed defaults are never installed. |
| `expected_delivery`, `expected_primary`, `expected_peer` | Compare the selected service parameter and both saved settings against the requirements. |
| `primary_without_profile_write`, `peer_without_profile_write` | Read the two counterfactual settings at the opening. Empty on subsequent jobs. |

CSV omits notes and raw responses. Local JSON and HTML can include free-form controller text. Review it before sharing.
