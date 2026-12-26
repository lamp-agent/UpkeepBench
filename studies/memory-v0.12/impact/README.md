# Will this change make an assistant ask again?

[Project](../../../README.md) · [中文](../../../docs/IMPACT.zh-CN.md) · [Decisions under missing information](../clarify/README.md) · [File observations](observations.json)

A two-person batch has all the instructions it needs before history compaction. Does it still have them after restart? Compare two local Nanobot commits. The check reports which batches now need a question, a wait or a pause. It runs the real storage class and computes the least work required of an ideal controller. No model or user account is needed.

## See the historical change offline

From a source checkout with Python 3.10 or later, run

```sh
python -m upkeepbench.memory.impact demo --out runs/impact.json
python -m upkeepbench.memory.impact inspect runs/impact.json
python -m upkeepbench.memory.impact check
```

| Nanobot revision | Ready | Wait | Ask | Both | Must pause | Failed controls |
|---|---:|---:|---:|---:|---:|---:|
| Parent [`c13df294`](https://github.com/HKUDS/nanobot/commit/c13df29457c287613c8606c4f9005c0b9f18bf68) | 54 | 36 | 72 | 36 | 18 | 0/2 |
| Fix [`7fd28c9f`](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f) | 216 | 0 | 0 | 0 | 0 | 0/2 |
| Later [`6847c70b`](https://github.com/HKUDS/nanobot/commit/6847c70b0e99da5f46742d0666df1f7e07fe936d) | 216 | 0 | 0 | 0 | 0 | 0/2 |
| Later [`49083148`](https://github.com/HKUDS/nanobot/commit/490831489f589cd9207f455ffa21d904082d0913) | 216 | 0 | 0 | 0 | 0 | 0/2 |

Reversing the change with `python -m upkeepbench.memory.impact demo --reverse` returns exit code 1. The earlier compactor loses two pending messages in all 72 workspaces. This affects 162 of 216 batches. The other 54 lose only references to finished jobs. The last two commits use byte-identical sets of 37 source files in this check. They document compatibility with one later implementation.

## Compare two commits in your repository

Use a Linux amd64 Docker engine, a local Git repository containing both commits and a new output filename. The tested checkout can be bare. Replace the two full commit IDs with your own.

```sh
docker pull --platform linux/amd64 python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
python -m upkeepbench.memory.impact compare --checkout ../nanobot --base c13df29457c287613c8606c4f9005c0b9f18bf68 --candidate 7fd28c9f061a3f8d57ccc1b173588e136224321f --workers 3 --out runs/change.json
python -m upkeepbench.memory.impact inspect runs/change.json --checkout ../nanobot --workers 3
```

`compare` reads committed blobs, ignoring local edits. It tries two file inventories, with 9 or 37 modules and import-only placeholders for dependencies outside the tested path. It uses the same [probe](../../../upkeepbench/memory/impact/probe.py) on both. The probe reads the user profile as bytes, so it also works on revisions where the storage class no longer reads profiles itself. The [worker](../../../upkeepbench/incidents/runtime.py) runs in a disposable, offline container. A second process restores the five files and reopens the store. Each distinct commit requires 148 workers in total. The concurrency limit is 1 to 8.

`inspect` recomputes the result from one report. Adding `--checkout` repeats the native operations and checks every source digest, file and read. On `check` this option replays all four published commits and requires all four in the repository.

| Exit | Meaning for CI |
|---|---|
| 0 | No newly lost pending record, cost increase or candidate integrity problem. Existing losses can remain. |
| 1 | At least one matched batch got worse, pending data was lost, or a candidate workspace failed a check. Gains elsewhere never cancel it. |
| 2 | Comparison incomplete. Check the reference workspaces, supported file layout, source inventory and runtime. |

## Read a specific failure

In `changes.worse`, `invoices-0000/none` means the first folder option for each person, both standing instructions first, and no scheduled copy. Find this key under `outcomes[commit].batches` and compare `route`, `pairs` and `optimal_first`. In `evidence.revisions[commit].reads` the same workspace key without the suffix points to two entries in `evidence.views`, one after compaction and one after restart.

The 72 fixed inputs cross contacts, target values and message order for invoices and reminders. Each receives the same three redelivery schedules. A separate control per service has processed five of six records. Keeping the last two is correct there. Disabling compaction fails that check.

The [scorer](../../../upkeepbench/memory/impact/scoring.py) checks exact file content and order, cursor consistency, restart stability and unchanged profiles. A missing instruction always leaves all three options possible for its author. This prevents conditional deletion patterns from revealing a target by elimination. The [solver](../../../upkeepbench/memory/clarify/bounds.py) prioritizes guaranteed delivery, then the fewest user interruptions, then the fewest waits. This yields the order shown in the table. All replies are truthful and a promised copy always arrives before the deadline.

This is a component test over synthetic service inputs. The amount of additional work reflects evidence available to a perfect controller. See the [paired controller study](../clarify/README.md) for what real model calls did with it.
