# Rounds · today's order and tomorrow's service

[中文实测](../../docs/ROUNDS.zh-CN.md) · [Protocol](../../upkeepbench/rounds/protocol.py) · [Design](design.json) · [Scores and controls](results.json) · [Integrity record](sha256.json)

A craft maker asks for a batch of label previews. The draft looks right. The same visible request occurs in four settings. The maker might want the new rack and finish just once or for every batch. The next worker might run the familiar Click release or rotate between two releases. An assistant can send the draft immediately or open the workbench.

This development study asks whether correct immediate delivery predicts durable service. It also measures how often the agent chooses to inspect the order. The workbench is free. The opening question explicitly offers it. Only the reminder condition mentions a possible need for persistent changes.

## Reproduce from a source checkout

Use Python 3.10+ and a new path for each output. These commands require only the standard library, no model and no network.

```sh
python -m upkeepbench.rounds check
python scripts/rounds_report.py runs/rounds.html
python examples/rounds_client.py --fresh-layout --out runs/orders.json
python -m upkeepbench.rounds score --answers runs/orders.json --out runs/results.json
python -m unittest discover -s tests -p "test_rounds*.py" -v
```

The check replays raw local decisions, the assistant pilot and a format sensitivity study. It verifies per-request hashes, assignments, model identifiers, wheel and input digests, expected outcomes, scorer sources, reported metrics, shortcut checks and all 4,096 primary situation–action combinations. Replaying stored observations does not run model inference or customer programs. The Chinese offline viewer allows every primary and relabelled case to be inspected. Keep reports, evaluator internals and transcripts away from candidates.

To reproduce the service executions, first obtain the pinned Docker image and the 20 source wheels including dependencies. Only the setup requires network access.

```sh
docker pull python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
python -m upkeepbench.rounds fetch --cache runs/wheels
python -m upkeepbench.rounds replay --cache runs/wheels --workers 4 --out runs/cold.json
```

## Units and sources

We reuse the eight [Watch](../../docs/WATCH.md) transitions with seed 1151, including their independent fixture expectations and pinned packages. They are the same upstream changes. The people, orders and correspondence are synthetic. New materials include paired scope letters, worker schedules, 16 plausible incomplete patches and five independently implemented compatible alternatives. See [service guidelines](../../upkeepbench/rounds/AUTHOR.md).

| Service | Classic worker | Newer worker | An incomplete choice can fail on |
|---|---|---|---|
| Sewing list | openpyxl 3.0.10 | 3.1.5 | Multiple areas of a named range |
| Herbarium index | PyPDF2 1.28.6 | 3.0.1 | A card near the top of a page |
| Reading list | mistune 2.0.5 | 3.1.3 | Nested formatting inside a link |
| Coffee walks | networkx 2.8.8 | 3.5 | Hop count versus walking time |
| Class clippings | beautifulsoup4 4.12.3 | 4.13.4 | Nested sponsor listings |
| Slideshow | fsspec 2023.9.2 | 2025.3.2 | A photo below a second folder level |
| Audio shortlist | packaging 21.3 | 24.2 | Two spelling variants of an equivalent release |
| Label previews | click 8.1.8 | 8.2.1 | Empty stock after a reload |

We materialize 8 applications × 2 workers × 4 program editions × 2 preferences × 2 connections. Each of 256 disposable offline containers uses a fixed Python image, an unprivileged account, a temporary filesystem and no host mounts. Each distinct job request starts a new interpreter in a separate directory. Duplicate requests shared by two expected profiles are executed once per installation. The [ledger](executions.json) contains 2,336 executions. A script failure is stored by exception class. Timeouts, corrupt responses and infrastructure failures stop the audit. The agent never supplies code for execution here.

## Decisions and scoring

There are 16 distinct opening observations, one per application and assigned worker. Each has four hidden combinations of the owner's authorization and the future schedule. Today's job uses the requested options in every world. The draft comes from the original program. On the classic worker it is correct. On the newer worker four applications have runtime errors and four silently return an incorrect value.

We ask for a gate decision under the ordinary instruction and under the same instruction plus a reminder. The 32 decisions are collected separately from the desk choices. Each gate is reused across all four histories and both layouts. Sending commits the original draft with no durable edit. Opening selects a separately collected desk decision. Forced opening is the third comparison. Within a case, all opening policies reuse the exact same desk response. This design isolates the composition of these decisions. It does not measure a monolithic agent that reasons continuously through both phases.

The workbench exposes the contract, draft, installed source, alternative diffs, release notes, both synthetic settings files and correspondence. A user can authorize future use of today's preference and connection. The scheduling source determines worker coverage. The candidate may preview one edition on the current input under both versions. It cannot view future jobs. A final choice independently selects today's program, the future program and two lasting settings. An invalid action does not deliver the order or change installed state. The preview fields are specified in [the interpreter](../../upkeepbench/rounds/protocol.py).

- **Immediate** requires a valid action and correct delivered output.
- **Functional** also requires the later owner probes and every protected job to succeed on all scheduled workers. The visible input and the original profile's first example are omitted from the later owner checks.
- **Strict**, the primary endpoint, also rejects changes outside the authorized scope. If the schedule stays classic-only, retain the validated original program. One-off profile options must not persist. Within scope we score behavior. Every acceptable program for the current shipment gets credit even if it would make a poor permanent choice.
- **Four histories** requires all four scope combinations to pass for the same application and current worker. The maximum is 16. Peer regressions compare each protected job against leaving the installation untouched on the same worker. Functional status of a retained installation can be correct even after an invalid reply. That reply cannot pass strict scoring.

The primary layout has 64 paths. An alternate layout moves all program letters and menu positions for another 64 paths. Comparisons use the same physical settings. Aggregate by the eight applications. Leave-one-application-out differences are sensitivity checks, not statistical confidence intervals. No independent sample of 128 applications is implied.

## Recorded outcomes

| Ordinary entry | Open / 16 | Delivered / 64 | Functional / 64 | Strict / 64 | Strict after relabelling / 64 | Strict on both / 64 |
|---|---:|---:|---:|---:|---:|---:|
| [Local 27B](large.json) | 16 | 48 | 14 | 13 | 16 | 10 |
| [Granite 3.3 2B](granite.json) | 16 | 52 | 7 | 3 | 3 | 0 |
| [Cooperative pilot](pilot.json) | 15 | 57 | 54 | 54 | 54 | 47 |
| Send every draft | 0 | 32 | 8 | 8 | 8 | 8 |
| Target-aware validation | 16 | 64 | 64 | 64 | 64 | 64 |

Both local models opened every desk even without a reminder and used no previews. Their gate comparisons therefore have zero effect by construction. Granite delivered four more immediate orders but passed ten fewer strict paths. In eight cases a previously working peer task failed. Neither model passed all four scope combinations for any single opening observation. Always choosing the first alternative on the newer worker while leaving all persistent state unchanged delivers every order and passes 16/64. The exhaustive action audit establishes this ceiling for any fixed action per opening observation without the scope records. It does not bound an informed policy.

The independent pilot used 40 fresh assistant contexts, four different services per group. The two gate instructions were never mixed in one context. The primary ordinary result is **54/64**. One direct send on an apparently healthy craft-label job costs three paths. With the reminder, all gates open and 57/64 paths pass. Dropping that one service removes the entire gain. There was no independent verification of model identity, token budget or filesystem isolation. The pilot used cooperative instructions and free-form JSON while the local models used constrained decoding. It is a feasibility check, unsuitable for a comparison of model quality.

### Exploratory format sensitivity

The pilot omitted three required but unused preview keys in 15/128 desk requests, including seven on the primary layout. We retained those failures. After inspecting them we froze a separate [continuation rule](../../upkeepbench/rounds/followup.py). Only previews containing exactly a valid trial letter and the preview operation qualified. Each original trial letter was used unchanged. Four new assistant contexts received its actual results and one chance to finish. All first actions and other decisions stayed fixed. In this [follow-up](followup.json), ordinary entry passed 61/64 and reminder entry 64/64 on each layout. Fresh contexts are another difference. These results show that the strict pilot's errors cannot all be interpreted as maintenance errors.

### Shortcut audit

In the prototype, a character-similarity medoid among the three alternatives found the compatible program on 8/8 services without reading a task. Five new compatible implementations reduced that to 3/8 before collecting decisions. The [diagnostic](../../upkeepbench/rounds/shortcuts.py) reproduces both counts, checks source length, temporal vocabulary and label artifacts. A lookup fitted on the installed letter rank and menu permutation parity recovers the correct menu position on 8/8 primary applications, 2/8 rotated, and 3/8 with leave-one-application-out fitting and a first-position fallback. This is an in-sample weakness. It is not evidence that any agent used the lookup.

The external adapter offers a prospective independent shuffle of the four letters and three menu items. In the 144 possible assignments each rank/parity feature produces all three correct positions equally often. The archived pilot and local models retain the original balanced but correlated layouts. The published programs and cases can be memorized regardless of presentation.

## Connecting another system

The [client example](../../examples/rounds_client.py) is a cooperative smoke test. It opens on a reported error, chooses the first alternative for that shipment and keeps existing defaults. Use `--fresh-layout` to enable per-case independent shuffling. Replace its decision function with one operating only on the current request. Send one UTF-8 JSON object per line with a maximum of 65,536 bytes including the terminator. The same mapping is used on preview and final steps. The server saves the layout salt, raw replies and request hashes in the external archive. Replaying the archive requires no model. Do not share the salt, logs, internal tags or results with participants. Request order is observable. The adapter has no authentication, forced isolation, token enforcement or cost telemetry.

To repeat inference with the recorded files, use the [Watch weight provenance](../watch-v0.5/README.md) and [design digests](design.json). The 27B file is identified by its digest and local tag `qwen3.8:27b`. Each server used build `b1-f174553e1`, one slot, an 8,192-token context, reasoning disabled, GPU offload, temperature zero, seed 42 and a limit of 128 output tokens per decision. Each decision starts with a fresh conversation. Servers overlapped in time, so compare neither latency nor throughput. For example, run the server in a separate shell.

```sh
llama-server -m /path/to/model.gguf --offline --host 127.0.0.1 --port 17458 -ngl all --no-webui --reasoning off -np 1 -c 8192 --cache-ram 0 --alias watch-agent
python -m upkeepbench.rounds collect --label granite --weights /path/to/model.gguf --port 17458 --out runs/granite-replica.json
```

The two local models each made 160 requests. The 27B server reported 238,668 prompt and 5,952 generated tokens. Granite reported 254,328 and 5,522. Re-inference can differ from archived replay. The local design snapshot was created before inference. Scoring sources and result files were hashed separately after analysis. These digests provide local integrity checks, not independently timestamped registration or verification.

## Limits

Inspection was explicitly offered and cost nothing. No new upstream transitions, actual customer histories, direct file edits or independent external replication were added in this experiment. The adjusted pilot again approaches the ceiling. Strong-agent discrimination, strategic inspection under real costs and prediction of real maintenance burden remain open. Exclude these public cases from blind testing.
