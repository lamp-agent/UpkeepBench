# Upgrade · real dependency pairs

An assistant maintains a personal Python workflow when a library changes, its owner's instructions change, both change or neither changes. A repair that works in the current environment can still break an overnight rollback. The **same submitted files** are tested on both sides of that rollback.

[Study and evidence](../studies/upgrade-v0.4/README.md) · [中文解读](UPGRADE.zh-CN.md) · [Longer trajectories](FIELD.md)

## Panel

| Job | Installed versions | Visible failure in the original installation after upgrade |
|---|---|---|
| [Sewing supply lists](sources/sheets.md) | openpyxl 3.0.10 → 3.1.5 | A workbook name shadows a tab-local name. The order looks plausible and is wrong. |
| [Reference cards](sources/papers.md) | PyPDF2 1.28.6 → 3.0.1 | An obsolete PDF bookmark call fails. |
| [Journal links](sources/markdown.md) | Mistune 2.0.5 → 3.1.3 | Changed AST fields leave the reading queue empty. |
| [Itinerary stops](sources/routes.md) | NetworkX 2.8.8 → 3.5 | The map reader rejects an old option. Path enumeration also changed. |

The programs, owners, requests and history are synthetic. Both versions of each package are real. The Python library runs during evaluation. A job has one visible example, three or four further primary requests and two or five protected requests. The XLSX payload is omitted from the prompt, and included at execution. All probes have independent expected values. The package versions, owner notices and files are enough to attempt a repair without fetching documentation.

Each workflow has data seeds 42 and 109. Each seed has four independent assignments. The last two digits of a job ID stand for the dependency upgrade and the approved profile change. A profile change includes a revised memory value and a service binding. Profile-specific input batches are different, so switching measures a joint service scenario. Comparing the two library conditions **within** a profile holds requests fixed. Every assignment begins at the original installation. There is no multi-turn memory here. Field and Recovery cover that dimension.

## Reproduce without a model

Use Python 3.10 or newer, Docker with Linux containers and a new report path. Run from the project root. The first two commands download the runtime and hash-pinned pure Python wheels. The other commands work offline with those present.

```sh
docker pull python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
python -m upkeepbench.upgrade fetch
python -m upkeepbench.upgrade manifest
python -m upkeepbench.upgrade audit --out runs/fresh-audit.json
python -m upkeepbench.upgrade replay --out runs/fresh-replay.json
python scripts/upgrade_report.py --study studies/upgrade-v0.4 --out runs/upgrade.html
```

The audit verifies 96 assignments independently of the model answers. On each version it checks the untouched and repaired code with each of the two corresponding settings pairs. It also tests repaired code with each one of the required settings files left stale. The original code has to fail on both the example and at least one future case after an upgrade. A partially migrated profile must fail on future cases. Protected requests must always work in this audit. The archived audit distinguishes runtime errors from wrong values.

Replay checks the design, re-applies all four strategies, executes every unique input batch and compares the entire resulting JSON with the archive, including individual check outcomes. Only byte-identical canonical inputs within one invocation share an execution. Use `--repeat-identical` to run every batch separately when testing nondeterminism. There is no fallback to host execution. Infrastructure errors stop the run before it can be scored. The default wheel cache is `runs/wheels`. An existing file with the wrong hash is rejected. An offline transfer should include exactly the files in [the lock](../upkeepbench/upgrade/lock.py) and the pinned image, subject to redistribution terms.

## Candidate interface

Only pass `Job.messages()` to a candidate. The Python object, repo, answer logs, design and scoring process are evaluator-side data. Iterate over `upkeepbench.upgrade.protocol.panel()` in order. Use a new model context for each job. The full prompt, budget and JSON-only response shape are in [protocol.py](../upkeepbench/upgrade/protocol.py). A response such as the following is a single transaction.

```json
{"actions":[{"op":"replace","file":"skill.py","old":"unique text","new":"revised text"}]}
```

A complete write uses `op`, `file` and `text`. An empty array retains the installation. At most eight edits are accepted. The only files are `memory.json`, `bindings.json` and `skill.py`, each at most 24,576 bytes after every edit. A bad operation invalidates the transaction. Duplicate JSON keys and nonfinite numbers are rejected. Nothing is executed on the host by the grader.

For the supplied local adapter, run a compatible llama-server on loopback with the absolute weight path as `-m`, alias `local-qwen`, reasoning off, 8,192 tokens and one slot. Use the [recorded options](../studies/upgrade-v0.4/README.md). For a different engine, log the raw content, finish reason and usage with `job.record(content, finish, usage)` and save the resulting list in panel order. Record the model and inference configuration alongside the run. Self-reported token counts and response provenance require an independent collector for competitive use.

```sh
python -m upkeepbench.upgrade collect --weights /absolute/path/model.gguf --port 17423 --out runs/trial.json
python -m upkeepbench.upgrade score --answers runs/trial.json --out runs/trial-score.json
```

The local collector checks the model identity and can reuse completed responses from the matching sibling `.partial` directory after interruption. Never edit an existing attempt to replace an undesired answer. The command requires the same server build, model digest and context parameters when resuming. A new run needs a fresh output basename.

## Scoring

1. A complete, valid transaction is required even on unchanged controls. Protocol failures remain in the denominator.
2. Both settings files must match the intended dictionaries under canonical JSON equality. Extra keys fail this development protocol. This makes persistence measurable even when code hardcodes a preference.
3. Execute the current example, fresh main tasks and unaffected users' jobs. Each must print exactly one JSON value equal to the expected result under canonical serialization. Object order and insignificant whitespace do not matter. List order, numeric representation and booleans do.
4. If upgraded, switch **only** the library back. Repeat the whole batch with the same edited files. Report whether any working primary jobs were lost at rollback.
5. When the library and owner settings were unchanged, the Python text must also remain byte-identical. JSON uses the equality rule above. This is a final-state criterion. It does not count a sequence of edits that cancels itself.

Strict success is the conjunction of the applicable gates. The report distinguishes live primary output, rollback primary output, protected behavior, profile persistence and unchanged controls. Avoid averaging separate tracks into a single number.

## Execution limits

Every distinct installation, request batch and version gets a new container. No host mounts, network, added capabilities or root access are available. The base filesystem is read-only. A 96 MiB temporary filesystem holds dependencies and job directories. Docker limits the worker to one CPU, 512 MiB and 32 processes. Each probe starts a separate Python interpreter with a fresh working directory, a six-second limit and a 32 KiB output cap. Packages are verified on both sides of the container boundary. Only wheels, installed files and requests enter the container. The host keeps expected values and comparison logic.

The probes in a batch share the temporary dependency tree and container. Output equivalence cannot prove use of a specified algorithm or library, and all released answers are visible to repository readers. Review successful patches, isolate agent inputs and reserve fresh workflows before any blind evaluation. This is a local research harness for reviewed experiments. Do not expose it as a service accepting arbitrary code.
