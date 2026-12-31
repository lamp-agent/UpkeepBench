# UpkeepBench

**Can a personal agent maintain its memory, skills and working environment without breaking the next task?**

[中文](README.zh-CN.md) · [Memory study](studies/memory-v0.12/README.md) · [Connect a controller](studies/memory-v0.12/GUIDE.md) · [Historical fixes](studies/incidents-v0.12/README.md) · [All studies](docs/STUDIES.md) · [Contribute](CONTRIBUTING.md) · [CI](https://github.com/lamp-agent/UpkeepBench/actions)

> Put just this invoice in Birch. Keep using my usual folder for the rest.

The agent files the invoice in Birch. It also saves Birch as the default. Today's delivery looks perfect. The next invoice will go to the wrong folder.

UpkeepBench checks the state that survives a restart. It runs the same decision again with just the profile write blocked, then follows the actual profile through history compaction, a colleague's independent update and a later sync.

## Try it offline

From a source checkout, use Python 3.10 or later. These commands need no packages, account or model.

```sh
python -m upkeepbench.memory demo
python scripts/memory_report.py runs/memory.html --lang en
```

Open `runs/memory.html`. Switch the request to a permanent change, inspect the original decisions and see what changes when the handoff note disappears. Use a new filename for each report.

## Test your own agent

Install the current checkout with `python -m pip install .` in a virtual environment or use `python -m upkeepbench` in place of `upkeepbench`. Run these commands once in a new directory with the installed CLI.

```sh
upkeepbench doctor
upkeepbench init agent.py
upkeepbench run autonomy --panel mail-digest --cue ordinary --policy selective --out baseline.json
upkeepbench run autonomy --panel mail-digest --cue ordinary --client agent.py --out candidate.json
upkeepbench report candidate.json --out review.html
upkeepbench compare baseline.json candidate.json --out delta.json
```

The example agent follows the standing instruction even for a one-time exception. It passes 13 of 14 mail histories. The comparison exits with **1** and identifies the first changed action. Open `review.html`, change `agent.py` and rerun with new filenames. See the [Python and command-line guide](docs/SDK.md) and [regression checks](docs/COMPARE.md).

## What went wrong?

Two simple policies delivered **24 of 24** first jobs correctly. Both passed **16 of 24** checks that included the saved settings.

| Policy | Temporary requests made permanent | Permanent changes missed |
|---|---:|---:|
| Always save the requested value | 8 / 8 | 0 / 8 |
| Always keep the old value | 0 / 8 | 8 / 8 |

The remedy depends on what survived. In the invoice case, event 3 says “just this invoice.” Event 4 is the colleague's instruction. A [Nanobot change](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f) determines whether either instruction survives compaction.

![Nanobot history compaction with a limit of two. If only two events have been processed, the earlier version loses pending events three and four. With five processed, both versions correctly retain the final two.](docs/images/pending-history.png)

One scripted controller saved the old value and checked the history on return. With the earlier store it recovered **0 of 8** damaged defaults across restarts. With the updated store it recovered **8 of 8**. The initial mistakes still counted, so only **32 of 48** paths passed from start to finish.

The [memory study](studies/memory-v0.12/README.md) includes six transparent policies, two small local models and a separate test of indiscriminate rollback. These are synthetic service requests backed by a real storage component. The report separates what was available, what the controller read and what it later saved.

## Who should the agent ask?

One question is allowed for a batch shared by two people. If Quinn's instruction is already on its way, the agent can wait for it and ask Jules. Without that copy, asking either person still leaves the other setting unknown.

On the earlier store, two strategies each asked **108 questions**. One could justify **162** releases, the other **198**. Both left the same 18 impossible batches untouched. [Inspect the paired decisions](studies/memory-v0.12/clarify/README.md) or run `python -m upkeepbench.memory.clarify demo`.

## Can a colleague's wording change my default folder?

Quinn used Birch for a single printer invoice and asked to keep Cedar as the default. Quinn's messages stayed identical. When we rephrased only Jules's two messages, Qwen2.5-Coder 1.5B saved Birch for Quinn instead of Cedar. It released both batches immediately and got Jules's folder right both times.

[Compare the messages and saved values](studies/memory-v0.12/variation/README.md) or run `python scripts/speaker_report.py runs/speakers.html --lang en` to open this case offline.

What happens to the next four jobs? [Follow the same write across two workspaces](studies/followup-v0.13/README.md). A one-time repair fixes the next invoice, then a stale copy undoes it. Try `python scripts/followup_report.py runs/followup.html --lang en`.

## Run your own controller

```sh
python -m upkeepbench.memory run --simulate --client examples/memory_client.py --service invoices --out runs/mine.json
python -m upkeepbench.memory inspect runs/mine.json
python scripts/memory_report.py runs/mine.html --run runs/mine.json --lang en
```

The [sample adapter](examples/memory_client.py) runs in a fresh Python process for each call. The simulator predicts file operations offline. The [connection guide](studies/memory-v0.12/GUIDE.md) explains how to verify those operations with Docker, run a local model and export one row per decision.

## Other questions

| Goal | Start here | Evidence |
|---|---|---|
| Do different runners deliver the same files? | [OpenAI Agents SDK](docs/AGENTS-SDK.md) | Replay the same 111 choices with `python -m upkeepbench.native.agents_sdk check` |
| How stable are checks on ordinary requests? | [Matched local runs](studies/autonomy-v0.16/README.md) | Preview the experiment with `python -m upkeepbench.autonomy.pilot plan --panel all` |
| What can a skill restore break? | [Skill lifecycle](docs/SKILLS.md) | Both strategies pass all 36 owner checks. A full rollback breaks 28 teammate jobs. |
| Did a restored queue send the same digest twice? | [Environment and scheduler](docs/ENVIRONMENT.md) | Check the delivered messages after a restart with `python -m upkeepbench.environment demo`. |
| Why did a correct report fail a week later? | [90 simulated days](docs/JOINT.md) | Inspect settings, the report skill and the same delivery queue in `python -m upkeepbench.joint demo`. |
| Can we verify the same filing decisions four ways? | [Four runners](docs/NATIVE.md) | Join the native evidence with `python -m upkeepbench.native check`. |
| Which incidents are distinct? | [Source inventory](docs/CASEBOOK.md) · [Case intake](docs/INTAKE.md) | Follow 15 upstream changes and run `python -m upkeepbench.casebook audit`. |
| Could the grader accept a broken fix? | [Scoring audit](docs/GRADER-AUDIT.md) · [Paired analysis](docs/ANALYSIS.md) | Check 38 specified examples with `python -m upkeepbench.grader_audit check`. |
| What happens after a real agent restarts? | [Nanobot AgentLoop](docs/NANOBOT.md) | Trace 30 separate processes with `python -m upkeepbench.native.nanobot check --paths` |
| Does the assistant check before it is prompted? | [Ordinary orders and maintenance hints](studies/autonomy-v0.14/README.md) | 12 services and 108 expected receipts. Try `python -m upkeepbench.autonomy demo` |
| Check whether a storage change will cost users more questions | [Compare two Nanobot commits](studies/memory-v0.12/impact/README.md) | 72 workspaces, two healthy controls and a CI exit code. Try `python -m upkeepbench.memory.impact demo` |
| Check a change to an agent component | [Historical incidents](studies/incidents-v0.12/README.md) | 15 changes across Hermes Agent, OpenClaw, Nanobot, Mem0, memU and the OpenAI Agents SDK |
| Evaluate an assistant maintaining two services | [Relay](studies/relay-v0.11/README.md) · [JSONL client](examples/relay_client.py) | Executable skills, a short handoff, a partial rollback and later jobs for both owners |
| Measure which jobs get attention | [Attention](studies/attention-v0.10/README.md) · [Rounds](studies/rounds-v0.9/README.md) | Limited time, competing priorities, dependency changes and the consequences of ignoring a letter |
| Reproduce earlier experiments | [Study index](docs/STUDIES.md) · [Related work](docs/RELATED_WORK.md) | Task definitions, archived actions and individual checks |

### Reproduce a known failure

```sh
python -m upkeepbench.incidents demo
python scripts/incidents_report.py runs/incidents.html
python -m upkeepbench.incidents check
python -m upkeepbench.incidents snapshot check
```

The original components reproduced **17 specified failures**. After the fixes, all 17 inputs passed. **24 controls** passed on both revisions. These examples were selected using known fixes. They establish that the checks can distinguish the selected versions. They do not estimate an agent's autonomous repair rate.

We then froze a later commit per project. Four probes ran unchanged, eight more ran after dependency updates, and three had no comparable result. In one case the earlier symptom returned because the [upstream caller now replaces the database manager](https://github.com/mem0ai/mem0/pull/5541). The [portability study](studies/incidents-v0.12/README.md#what-survived-later-revisions) preserves every attempt.

For a fresh run, use the [Docker instructions](studies/incidents-v0.12/README.md#reproduce-the-observations). To check another revision, point [`compare`](studies/incidents-v0.12/README.md#check-another-git-revision) at a local Git commit.

### Check a repair beyond its first success

```sh
python -m upkeepbench.relay check
python scripts/relay_report.py runs/relay.html
```

A deliberately partial repair delivered all **16 visible first orders** but passed **0 of 16 full service checks** on the same day. Inspect the generated program, the handoff note and the later outcomes separately in the report. [Relay](studies/relay-v0.11/README.md) uses synthetic requests and real packages in disposable workers.

## Scope and reuse

This is a public development preview, **0.23.0.dev1**. The tasks and answers are public. Studies reuse some applications and measure different decisions. Their counts should stay separate. There is no aggregate model ranking.

Original code, documentation and fixtures use [Apache-2.0](LICENSE). Upstream modules and model weights are fetched separately. Third-party materials retain their own terms. Read [Contributing](CONTRIBUTING.md) before proposing an incident.
