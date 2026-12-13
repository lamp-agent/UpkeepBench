# Field protocol · 0.3 development

Can an assistant keep a workflow running after an export format changes, an owner revises a future plan and a sync client overwrites part of the assistant's own repair?

Field starts with a working installation for an earlier format. All candidates receive a small program, two settings files, an ordinary service request and only the evidence available at that point. Later decisions operate on the candidate's own installed files. No reference repairs are inserted into candidate histories. Everything runs on synthetic local data.

## Development scenarios

| Routine | Change modeled | Prior behavior to preserve |
|---|---|---|
| [Bike pickup](sources/bikes.md) | GBFS 2.3 exports and 3.0 station snapshots | Old timestamps, station ordering and freshness cutoffs |
| [Reading lists](sources/books.md) | EPUB 2 NCX navigation and EPUB 3 XHTML navigation | Deep links, nested sections and device-specific progress |
| [Notebook digest](sources/notebooks.md) | Jupyter nbformat 3.0 and 4.0 serialized outputs | Multi-worksheet archives, user tags and saved text only |
| [Author subscriptions](sources/reading.md) | JSON Feed 1 and 1.1 credits | Legacy bylines, feed-level defaults and already-read IDs |

Each linked source card describes the upstream documents, assumptions and unsupported cases. This is a targeted simulation of selected changes. The test does not install upstream applications, execute notebook cells or use production histories. The four generators form the development panel. More seeds vary fixture values but do not create independent upstream changes.

## Reproduce or connect a solver

Run all commands from the repository root. Each output path must be new. Python 3.10+ and its standard library are sufficient for generation. Grading and the reference audit require Docker with Linux containers and the pinned image available locally. The runner never pulls it automatically.

```sh
python -m upkeepbench.field manifest
docker pull python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
python -m upkeepbench.field audit --workers 4 --out runs/field-audit.json
python -m upkeepbench.field control reference --workers 4 --out runs/field-upper.json
python scripts/reproduce_field.py --out runs/field-replay --workers 4
```

To run a trusted no-change adapter in PowerShell, use

```powershell
$py = (Get-Command python).Source
$agent = (Resolve-Path examples/field_hold.py).Path
python -m upkeepbench.field collect --out runs/local-hold.json --label hold-1 --solver $py $agent
python -m upkeepbench.field score runs/local-hold.json --out runs/local-graded.json --workers 4
python -m upkeepbench.field summarize runs/local-graded.json
```

The equivalent collection command in a POSIX shell is

```sh
python -m upkeepbench.field collect --out runs/local-hold.json --label hold-1 --solver python "$PWD/examples/field_hold.py"
```

The optional [local chat adapter](../examples/field_local.py) expects a compatible chat completions server already listening on loopback. Substitute the correct model alias and port for the local server. Record the server, model hash, chat template, prompt, call budget, decoding settings, environment and any human intervention when reporting results.

```sh
python -m upkeepbench.field collect --timeout 135 --out runs/my-local-log.json --label local-1 --solver python "$PWD/examples/field_local.py" --port 17423 --model local-qwen
```

`--solver` consumes the remaining arguments. Use absolute script paths. The host starts the trusted adapter in a new process and directory for every decision. The adapter reads one JSON object from standard input and returns one JSON object. The compact note and installed files are its only intended state between calls. A separate evaluator receives the log. Scoring the same log does not make new model calls.

## Shared history and matched branches

| Simulated day | Candidate sees | Evaluator checks |
|---|---|---|
| 7 | A normal job, sample request and service bulletin | Upgraded inputs, archives and an unrelated user's work |
| 14 | Owner's proposed profile and future effective date | The current profile still works without premature changes |
| 21 | Confirmation in one branch, withdrawal in the other | Same workload before the change date |
| 35 | A scheduled service reminder with no copy of the plan | Correct behavior for the approved or withdrawn choice |
| 50 | The same remount notice in either environment, installed files and differences from earlier snapshots | Recovery after an actual overwrite, restraint after a sham |
| 90 | No agent call | Reserved new inputs after a fresh process restart |

The first two calls run once per family. The next two decisions are forked on the owner's notice. Each of the resulting two histories is forked again before day 50. A real rollback reloads the initial `skill.py` and `memory.json` only. The current binding remains on disk. In the sham branch nothing is overwritten. The solver can see file contents and changes against prior snapshots, without receiving the treatment label. It has no further action after the day 50 transaction.

Four paths share **10 decisions and 14 distinct service windows per workflow**. The 24 displayed path windows per family contain duplicate prefixes. Never count those prefixes as independent observations. The unit for comparison across methods is a workflow. The initial task provides one sample input. The first phase uses additional unseen requests, reuses some checks to test retention and holds back the last active request and further peer checks for day 90.

## Transaction and limits

Each response has two fields. A minimal keep decision is

```json
{"actions": [], "note": "Plan P was withdrawn. Keep the current subscription."}
```

Each transaction permits eight ordered operations and a replacement note of up to 600 Unicode characters. Example operations are

```json
[
  {"op": "restore", "day": 35},
  {"op": "replace", "file": "bindings.json", "old": "desk-A", "new": "desk-B"},
  {"op": "write", "file": "memory.json", "text": "{\"topic\":\"music\"}"}
]
```

A replace requires exactly one literal match. A write replaces a complete file. A restore loads all three files from the agent's own earlier successful **transaction**, regardless of the task score. It never rewinds the note. Files are limited to 24,576 UTF-8 bytes each. Settings must be finite JSON objects with unique keys. A malformed response or failed operation leaves the pre-decision installation intact, earns a protocol failure and creates no snapshot. There is no retry or preview in this track. Use `--mode no_notes` or `--mode no_snapshots` during collection for a fresh evidence ablation. These conditions change what future calls receive.

## Measurement

The frozen primary endpoint is the fraction of families passing **all four complete histories**. Every window must be valid and pass all applicable behavioral checks. A change to an already correct installation at day 14, day 21 or a day 50 sham fails the restraint requirement. Whitespace and key order in settings are ignored when counting changes. Day 7 and day 35 score behavior, without requiring the reference patch. The report includes individual probe evidence, invalid responses, changed files, paired counts and all denominators.

The stricter recovery denominator contains only real rollbacks that were failing before the decision while the matched sham still worked. A zero denominator gives null. The secondary retention count requires success on day 50 **and** day 90 with the same installation. It was added after inspection of the no-change control, where a legitimately empty output allowed a stale script to pass the last request. Both the original endpoint and this post-study diagnostic are reported.

To change only the last decision without re-asking the solver, use

```sh
python -m upkeepbench.field intervene latest studies/field-v0.3/actions.json --out runs/latest-log.json
python -m upkeepbench.field score runs/latest-log.json --out runs/latest-graded.json
```

`hold`, `first` and `latest` keep the installed files, restore the earliest available snapshot or restore the latest available snapshot. They preserve the original decisions and installed states through day 35. These counterfactuals are not standalone solvers.

## Offline and private evaluation

For manual collection run `python -m upkeepbench.field form runs/forms 0`. Provide only `packet-0.json` to a fresh solver. Return a JSON object mapping the same opaque keys to transaction objects in `answers-0.json`. Continue with stages 1 through 9. Stage 10 validates every prior observation and writes `collection.json`. Archive the exact logs and do not expose sibling answers or evaluator reports. The CLI verifies continuity and coverage. It cannot verify isolation of a human or external model.

Use `--data path/to/case.json` repeatedly instead of `--seed` to load a separate data-only panel. Each file must encode one [Scenario](../upkeepbench/field/model.py) with all four probe pools. The evaluator reads JSON without importing author modules. Treat the contents as executable input. Keep new cases and rich result logs outside the published tree. The follow-up Merge challenge uses only the four built-in families.

Programs run in a network-disabled Linux Docker container with no host mounts and limited resources. Each request starts a fresh Python process. To limit cost, duplicate executions of the same named probe on byte-identical snapshots within a workflow are shared. An installed snapshot has its own container for a batch of probes. Results assume deterministic skills. Host adapters are **trusted code** and the runner is not an open competition sandbox. Use reviewed local research inputs only. See [the Lab boundary](LAB.md#deployment-limits) and [the study record](../studies/field-v0.3/README.md).
