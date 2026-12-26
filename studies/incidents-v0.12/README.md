# Historical maintenance failures

[UpkeepBench](../../README.md) · [中文](../../docs/INCIDENTS.zh-CN.md) · [Inputs](../../upkeepbench/incidents/cases/) · [Probes](../../upkeepbench/incidents/probes/) · [Observations](ledger.json) · [Results](results.json)

A history store has room for two entries. It holds six events. The assistant has processed events 1 and 2. Should compaction keep only 5 and 6? Doing so silently discards two events the assistant still needs. If it has processed through 5, keeping 5 and 6 is fine. [Nanobot's change](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f) distinguishes these cases.

## Try it offline

Use a source checkout and Python 3.10 or newer. Run all commands from the repository root. The following use only the standard library.

```sh
python -m upkeepbench.incidents demo
python -m upkeepbench.incidents list
python -m upkeepbench.incidents check
python scripts/incidents_report.py runs/incidents.html
```

Open the HTML file locally. Select any change to compare inputs, both observations and the expected behavior. Use a new output filename on repeat runs. The demo also accepts a single ID such as `--id sdk-batch`. The archive includes the answers.

## What ran

We chose **15 public changes in six repositories** whose before and after behavior we could exercise in a small, isolated environment. The histories and data are written for this study. The tested functions come from the original upstream files. Each run starts in a new container with the same input and probe on both revisions. It receives neither an answer nor a revision label. The host compares the result after exit.

| Project | Changes | Fault inputs | Controls | What the observations cover |
|---|---:|---:|---:|---|
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) | 4 | 6 | 6 | Skill ownership and interrupted updates, recurring schedules, exact memory edits |
| [OpenClaw](https://github.com/openclaw/openclaw) | 3 | 3 | 7 | Full-text recall, session cleanup decisions, voice configuration migration |
| [Nanobot](https://github.com/HKUDS/nanobot) | 3 | 3 | 4 | Pending history, job deadlines across restart, local triggers |
| [Mem0](https://github.com/mem0ai/mem0) | 2 | 2 | 3 | SQLite history reset and migration |
| [memU](https://github.com/NevaMind-AI/memU) | 2 | 2 | 3 | Planned writes for similar skill names and indexed note segments |
| [OpenAI Agents SDK](https://github.com/openai/openai-agents-python) | 1 | 1 | 1 | SQLite batch interruption, lock release and the next commit |
| **Total** | **15** | **17** | **24** | **82 observations** |

All 17 fault inputs produced the specified historical behavior before the change and matched the expected result after it. All 24 controls matched on both sides. A second run with reversed submission order matched all 82 observations field for field.

These are **retrospective reproduction results**. Selection, probe design and symptom descriptions used the known fixes. They measure the ability of a check to distinguish two versions under these inputs. They cannot estimate failure prevalence, autonomous repair rates or relative quality across projects. Count related inputs together. Two edits to one store still concern one upstream change.

The scope of each claim is recorded in its [case definition](../../upkeepbench/incidents/cases/). Some probes reopen files or query SQLite. Others exercise a planner. The session cleanup case measures whether sync is scheduled, without deleting rows. The memU cases stop at intended writes. Import placeholders, time controls and unused optional dependencies are documented per case.

## Reproduce the observations

Use Docker with Linux/amd64 support. Print and run the image pull commands once. Fetch the sources for the selected IDs. Only the fetch step and image pulls need network access.

```sh
python -m upkeepbench.incidents images
python -m upkeepbench.incidents fetch --id nano-memory
python -m upkeepbench.incidents rerun --id nano-memory
```

For the complete study, fetch both images, then run

```sh
python -m upkeepbench.incidents fetch
python -m upkeepbench.incidents rerun --workers 3
python -m upkeepbench.incidents rerun --workers 3 --reverse
```

`fetch` checks the byte length and SHA-256 of 122 revision/path pairs against [design.json](design.json). It caches files under `runs/incidents/sources`. Use `--cache PATH` on both commands to change the directory. To avoid remote downloads, use `fetch --id nano-memory --checkout ../nanobot` with the two commits and blobs already present. A content mismatch stops the run. The package does not install or import upstream code on the host.

Each worker runs unprivileged with a read-only root filesystem, a temporary workspace, no host mounts and no network. The pinned Python and Node launchers load selected modules only. Use a dedicated Docker environment and reviewed source. Resource limits bound the guest. A container or import failure invalidates a historical replay.

## Check another Git revision

Pick a local Git repository containing the relevant source files. A working tree is optional. Pass a full commit ID. Local edits and Git replacement refs have no effect. This example uses the known parent and fix to calibrate a CI job.

```sh
python -m upkeepbench.incidents compare --id nano-memory --checkout ../nanobot --revision c13df29457c287613c8606c4f9005c0b9f18bf68 --out runs/parent.json
python -m upkeepbench.incidents compare --id nano-memory --checkout ../nanobot --revision 7fd28c9f061a3f8d57ccc1b173588e136224321f --out runs/fix.json
python -m upkeepbench.incidents inspect runs/fix.json
```

Repeat `--id` for additional changes from the same project. `compare` writes a new JSON file with the revision, source digests, observations, differing fields and coverage. `inspect` checks internal consistency and recomputes results without executing code. A candidate report alone does not authenticate its producer.

| Exit | Meaning | How to use it |
|---:|---|---|
| 0 | All selected inputs match their expected behavior | Check whether the selected files changed at all |
| 1 | At least one complete observation differs | Review the contract and fields before calling it a regression |
| 2 | The comparison is incomplete or invalid | Fix setup, source paths or imports before drawing conclusions |

A `historical` mismatch reproduces the exact original symptom. A different fault-input mismatch is `other_mismatch`. A failed protected behavior is `control_mismatch`. A missing module or guest error is `incomplete`. If results mix mismatches and missing evidence, exit 2 takes precedence.

## What survived later revisions?

On 2026-12-26 we selected one default-branch commit per repository, then applied **all** frozen probes with their original source lists. [Snapshot plan](../../upkeepbench/incidents/adapters/snapshot.json) · [Direct attempts and retries](snapshot.json)

| Attempt | Changes completed | Observed inputs | Matched the historical expectation |
|---|---:|---:|---:|
| Original source list and imports | 4 of 15 | 10 | 9 |
| Additional coverage after updating dependencies | 8 of the 11 remaining | 21 | 21 |
| Still unavailable | 3 | 0 of 10 | Unknown |

One direct case, `memu-skills`, uses the same file bytes as the historical fix. The eight adaptations add or relocate dependencies and, where needed, preload imports. All reuse the original probe body, inputs and evaluator. The first attempt remains in the record. Two OpenClaw entry points changed shape and the Hermes job writer now calls a larger configuration stack. These three changes have no comparable outcomes here.

**Why a matching symptom deserves review.** The [earlier Mem0 reset](https://github.com/mem0ai/mem0/blob/3f2d5bee34379a6a4a5db37d19c4c5b37f376a14/mem0/memory/main.py#L588-L598) reused a database manager. On the later revision, writing through that same manager after reset failed, just like the old fault. Reopening succeeded. [A subsequent change](https://github.com/mem0ai/mem0/pull/5541) deliberately changed the lifecycle. [The caller](https://github.com/mem0ai/mem0/blob/01e71093f862b7a76d83384433f7be3a955da06e/mem0/memory/main.py#L2155-L2157) replaces the manager and the [storage test](https://github.com/mem0ai/mem0/blob/01e71093f862b7a76d83384433f7be3a955da06e/tests/memory/test_storage.py#L284-L301) expects the tables to disappear. The old check detects an integration assumption. It offers no evidence that the public client currently loses the next write.

```sh
python -m upkeepbench.incidents snapshot check
python -m upkeepbench.incidents snapshot fetch
python -m upkeepbench.incidents snapshot rerun --workers 3
python -m upkeepbench.incidents compare --adapted --id nano-memory --checkout ../nanobot --revision 6847c70b0e99da5f46742d0666df1f7e07fe936d --out runs/later.json
```

The first command is offline. Fetch checks the recorded source inventory, including a pinned Pydantic naming helper for two Nanobot probes. Rerun reproduces the saved observations and execution categories. It uses the recorded list of absent paths. To verify path absence independently, use `compare` on the exact local Git commit. The explicit `--adapted` option uses the later dependency profile for supported probes.

## How the archive is scored

Each condition has an input and a complete healthy answer. A fault also has a `symptom` object describing exactly the differing fields before the fix. To reproduce the fault, the old observation must equal the healthy answer with just those fields replaced. An unrelated error cannot earn credit. A change qualifies only if all fault conditions reproduce and all controls remain intact. JSON types, the order of values inside lists and the set of keys matter.

[The design](design.json) binds cases, probes, worker commands, image digests and every input file. [The ledger](ledger.json) holds complete observations. [The results](results.json) identify every differing field. The offline verifier recomputes all decisions and checks the published digests. Fresh replay also compares raw values, including those that have no effect on a pass count.

To propose an additional incident, see [Contributing](../../CONTRIBUTING.md). Keep the old snapshot intact when a new API requires a new contract.
