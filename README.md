# UpkeepBench

**Can a personal agent maintain its memory, skills and working environment without breaking the next task?**

[中文](README.zh-CN.md) · [Historical fixes](studies/incidents-v0.12/README.md) · [Agent studies](docs/STUDIES.md) · [Connect an agent](studies/relay-v0.11/README.md) · [Contribute](CONTRIBUTING.md) · [CI](https://github.com/lamp-agent/UpkeepBench/actions)

An assistant has processed two of six events. Its history limit is two. A cleanup that keeps the last two events silently loses work. Now move the progress marker to event five. The same cleanup is correct.

![Nanobot retained only events 5 and 6 before the fix. With two processed, the fix keeps 3 through 6. With five processed, both versions keep 5 and 6.](docs/images/pending-history.png)

This [Nanobot change](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f) is one of **15 upstream fixes** in UpkeepBench. Each has fault inputs and nearby healthy controls. Agent studies add a second question. Given a normal request, will the assistant recognize a lasting problem, make the right change and preserve another user's settings?

## Try it in a minute

Use Python 3.10+ from a source checkout. These commands work offline with no dependencies or keys.

```sh
python -m upkeepbench.incidents demo
python scripts/incidents_report.py runs/incidents.html
```

Open the HTML file locally. Inspect the inputs, original commits, before and after observations, and a later revision. Choose a new output filename for another run.

## What can I evaluate?

| Goal | Start here | Evidence |
|---|---|---|
| Check a change to an agent component | [Historical incidents](studies/incidents-v0.12/README.md) | 15 changes across Hermes Agent, OpenClaw, Nanobot, Mem0, memU and the OpenAI Agents SDK |
| Evaluate an assistant maintaining two services | [Relay](studies/relay-v0.11/README.md) · [JSONL client](examples/relay_client.py) | Executable skills, a short handoff, a partial rollback and later jobs for both owners |
| Measure which jobs get attention | [Attention](studies/attention-v0.10/README.md) · [Rounds](studies/rounds-v0.9/README.md) | Limited time, competing priorities, dependency changes and the consequences of ignoring a letter |
| Reproduce earlier experiments | [Study index](docs/STUDIES.md) · [Related work](docs/RELATED_WORK.md) | Task definitions, archived actions and individual checks |

### Reproduce a known failure

```sh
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

This is a public development preview, **0.12.0.dev1**. The tasks and answers are public. Studies reuse some applications and measure different decisions. Their counts should stay separate. There is no aggregate model ranking.

Original code, documentation and fixtures use [Apache-2.0](LICENSE). Upstream modules and model weights are fetched separately. Third-party materials retain their own terms. Read [Contributing](CONTRIBUTING.md) before proposing an incident.
