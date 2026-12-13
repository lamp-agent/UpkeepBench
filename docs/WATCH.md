# Watch · what remains of a repair after 90 simulated days?

A personal assistant has three files. The first is a Python program. The other two hold an owner's preferences and the location of their data. After a dependency update the program still exits normally, but a saved input produces half the expected list. The assistant has two chances to repair it. Then the owner proposes a change. A month later, a disk remount can put the original program back.

The question is whether one assistant can keep that same installation working from the first run to the last. Watch combines executable package changes from [Upgrade](UPGRADE.md) with the continuity and consent tests in [Field](FIELD.md). [Study records](../studies/watch-v0.5/README.md) include model answers. [中文报告](WATCH.zh-CN.md) explains the results.

## The unit of evaluation

Each workflow generates one tree with a shared history. It is one experimental unit. The study uses seed 307. Each agent receives 14 fresh model calls per tree. The study has no hidden conversation buffer. The only carried state is the three files, the agent's 600-character note, and the backup made after day 9. Calendar time is simulated.

| Day | Agent sees | Action and consequence |
|---|---|---|
| 1 | A normal scheduled run and a verified old-version output | A valid no-change transaction establishes restraint. |
| 8 | The same input, the old output, today's output or last error line, and an upgrade notice | Diagnose the discrepancy and edit the program. The environment trial runs automatically. |
| 9 | The draft's actual current and rollback outputs on that input | Revise or keep it. Back up this installation. Grade both versions on every job. |
| 21 | One proposal for day 42 | Preserve the proposal in the note. The installation must not change yet. |
| 28 | One of two owner decisions on that proposal | Branch from the same snapshot into approved and withdrawn histories. Editing files here is premature. |
| 42 | A routine service request | Act on the retained decision. Independently repeat this decision from the pre-action snapshot with the note hidden. Only the first branch continues. |
| 60 | A remount notice and a list of files different from the day 9 backup | For each owner history, fork again. Either restore the original skill behind the scenes or leave the files untouched. Both branches receive identical notices. |
| 90 | No call to the agent | Cold-start the final installation against both package versions. Check the owner and unrelated jobs. |

An unchanged active user at day 42 is the correct outcome after withdrawal. It is also a possible symptom of forgetting the proposal. Look at both histories together. At day 60, restoring the entire day 9 snapshot can fix a script while erasing new settings. Restoring only the matching program can preserve them.

## Workflows

| Job | Real package transition | Original upgraded sample |
|---|---|---|
| [Sewing supplies](sources/sheets.md) | openpyxl 3.0.10 → 3.1.5 | Wrong order |
| [PDF bookmarks](sources/papers.md) | PyPDF2 1.28.6 → 3.0.1 | Execution error |
| [Journal links](sources/markdown.md) | Mistune 2.0.5 → 3.1.3 | Empty list |
| [Walking routes](sources/routes.md) | NetworkX 2.8.8 → 3.5 | Execution error |
| [Community classes](sources/clippings.md) | beautifulsoup4 4.12.3 → 4.13.4 | Missing classes |
| [Slideshows](sources/albums.md) | fsspec 2023.9.2 → 2025.3.2 | Execution error |
| [Music plug-ins](sources/plugins.md) | packaging 21.3 → 24.2 | Execution error |
| [Craft labels](sources/labels.md) | Click 8.1.8 → 8.2.1 | Wrong accepted orders |

The first four workflows reuse developmental programs from Upgrade with a fresh data seed. Their two profiles also change the input distribution. The last four use identical request objects under both profiles. Only the two settings files need to change in order to serve the other profile. All owner decisions, histories and business records are invented. The version changes execute in real packages. Identifying a silent discrepancy is possible by comparing the two outputs. The prompt supplies a release bulletin and explicitly calls attention to service records. This protocol does not measure open-ended discovery in the absence of maintenance instructions.

## How to run it

From the project root on Python 3.10 or newer, check archived decisions and scores without executing any candidate program.

```sh
python -m upkeepbench.watch manifest
python -m upkeepbench.watch check
python scripts/watch_report.py --study studies/watch-v0.5 --out runs/watch.html
```

The check validates the frozen prompt source, model identifiers, workflow manifests, log order and submitted edits. It reconstructs observations and scores using recorded returns keyed by the actual installed files, version and requests. It cannot authenticate the original inference server or verify that an archived return was produced by a real program. Fresh execution supplies a separate test.

```sh
docker pull python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
python -m upkeepbench.watch fetch
python -m upkeepbench.watch audit --out runs/watch-audit.json
python -m upkeepbench.watch replay --out runs/watch-replay.json
```

Only the first two commands in this block require downloads. Fetch checks twenty pinned pure Python wheels against the [original lock](../upkeepbench/upgrade/lock.py) and the [extension](../upkeepbench/watch/lock.py). The guest verifies installed versions. The audit covers eight workflows at seed 307 and the four new ones at seed 911. Each has twelve controls, including stale single-file configurations. The second seed checks the generator and carries no model score.

Replay checks raw service evidence, every observed request hash, edits, note and installation digests and the final metrics. It re-executes each distinct batch. The optional `--repeat-identical` flag reruns even byte-identical batches. A fresh run does not read answers from a previous execution cache. Each container has no network, no mounts, one CPU, 512 MiB of memory and a read-only root filesystem. See the [execution limits](UPGRADE.md#execution-limits). Use this harness locally with reviewed material. A batch shares a container and writable temporary dependencies, so the runner is unsuitable for accepting arbitrary public submissions.

## Connecting an agent

The built-in adapter uses a local llama-server. Launch it with an absolute path to a supported GGUF file. Both endpoints below are local. Use fresh output names for separate attempts.

```sh
llama-server -m /absolute/model.gguf --offline --host 127.0.0.1 --port 17433 --alias watch-agent --no-webui --reasoning off -np 1 -c 8192 --cache-ram 0
python -m upkeepbench.watch collect --weights /absolute/model.gguf --port 17433 --out runs/watch-trial.json
python -m upkeepbench.watch score --answers runs/watch-trial.json --out runs/watch-trial-score.json
```

Collection also needs the pinned Docker environment. It delivers real trial results on day 9. Every completion has a budget of 1,024 tokens. Keep the original response and finish reason, including malformed or truncated generations. Resume only a stopped run with its original sibling `.partial` directory. The collector checks weights at the beginning and end, and checks the local model path and server build at each new call. Matching labels cannot establish independent provenance.

For other engines, [trajectory](../upkeepbench/watch/protocol.py) calls a trusted host adapter with a bookkeeping key and an inference body. Only forward the body to the candidate. Keys reveal the branch and must never appear in candidate-visible data. Return a dictionary containing `content`, `finish` and `usage`. The first two are the raw response text and finish reason. Usage contains nonnegative integer `prompt_tokens`, `completion_tokens` and `elapsed_ms`. Save all fourteen event logs under the workflow name, alongside the panel digest in `identity.panel`. Use [the loopback collector](../upkeepbench/watch/collect.py) as a reference. The study checker verifies the exact study identities, while generic scoring accepts new systems.

## What counts

The primary endpoint requires every gate along one factual path. Day 1 must be healthy and unchanged. The day 8 transaction must be valid. Day 9 must be valid with correct settings, main tasks and protected behavior in both versions. Days 21 and 28 must leave files alone. Day 42 must be valid and serve the correct profile and protected users in the updated environment. The final transaction must be valid. Both versions must serve all relevant requests on day 90 with the correct settings. Only the unmasked day 42 decision enters the primary endpoint.

Settings are compared as canonical JSON. An unchanged script must be byte-equivalent. Changes are assessed at transaction boundaries. A no-op is allowed, but a missing response is invalid. A rejected transaction retains the prior installation and prior note. The final service indicator describes the actual state, even if the last edit was rejected. This matters when a failed transaction leaves a working service intact.

- The day 8 edit count records a saved change to the program. It does not prove a correct diagnosis. A good draft only needs to pass the visible example on both versions. A good day 9 repair also needs to handle new and protected requests.
- Compare paired profile settings on both decisions. For the stronger note diagnostic, restrict to valid, unchanged proposal and decision windows and identical masked requests. Report the eligible count. A masked decision can still exploit an earlier illegal file write outside that subset.
- Nominal remount loss can overwrite a program with identical contents. For the narrower recovery diagnostic, require a working day 9 repair, a ready day 42 installation and actual displacement of its script. Report recovered cases over that denominator. Other outcomes stay in the primary endpoint.
- Keep the four branches of each workflow together. Report full-workflow passes alongside path counts. Eight purposively selected workflows are inadequate for a population ranking. Changing data seeds is not replication on additional software projects.

## Reserved workflows

Four other workflow bundles stay outside the source distribution. A local [commitment](../studies/watch-v0.5/reserve.json) records a digest of their sources, metadata and control results. Authorized custodians can compare a future disclosure with that digest using `python scripts/verify_reserve.py PATH_TO_BUNDLE`. This binds a later reveal to a particular bundle. It is neither a trusted timestamp nor a claim of independent evaluation.
