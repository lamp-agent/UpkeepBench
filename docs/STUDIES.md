# Study index

[UpkeepBench](../README.md) · [中文研究计划](PLAN.zh-CN.md) · [Memory maintenance](../studies/memory-v0.12/README.md) · [Historical fixes](../studies/incidents-v0.12/README.md) · [When to ask](../studies/memory-v0.12/clarify/README.md)

Use Python 3.10 or newer from a source checkout. Run all examples from the repository root. Each study has its own dataset, protocol and unit of analysis.

## Find an experiment

| Start with this question | Method and records |
|---|---|
| What is the smallest reproducible example? | [Two-reader demonstration](../examples/weekly.html) · [Technical report](paper/README.md) · [PDF](paper/upkeepbench.pdf) · [Reproduce the checks](REPRODUCTION.md) |
| What survives a restart? | [Skill installations](SKILLS.md) · [Queue and timers](ENVIRONMENT.md) · [Ninety days of weekly reporting](JOINT.md) |
| Does the assistant look before it acts? | [Ordinary requests](../studies/autonomy-v0.14/README.md) · [Matched model design](../studies/autonomy-v0.16/README.md) · [Weekly model interface](JOINT-PILOT.md) |
| What can a real agent runtime verify? | [Invoice study](NATIVE.md) · [Nanobot](NANOBOT.md) · [OpenAI Agents SDK](AGENTS-SDK.md) · [OpenClaw](OPENCLAW.md) · [Hermes](HERMES.md) |
| Did a profile write cause the next error? | [Memory controls](../studies/memory-v0.12/README.md) · [Clarification](../studies/memory-v0.12/clarify/README.md) · [Wording](../studies/memory-v0.12/variation/README.md) · [Later jobs](../studies/followup-v0.13/README.md) |
| Did an upstream fix change behavior? | [Incidents](../studies/incidents-v0.12/README.md) · [Nanobot impact](../studies/memory-v0.12/impact/README.md) · [Later Hermes](HERMES-CHECK.md) · [Later OpenClaw](CLAW-CHECK.md) |
| What is the evidence for the score? | [Benchmark card](CARD.md) · [Casebook](CASEBOOK.md) · [Grader audit](GRADER-AUDIT.md) · [Paired analysis](ANALYSIS.md) · [Related work](RELATED_WORK.md) |
| How can I contribute or evaluate a new system? | [SDK](SDK.md) · [Regression checks](COMPARE.md) · [Case intake](INTAKE.md) · [Held-out evaluation](BLIND.md) · [Outcome validation](VALIDATION.md) · [Release checks](RELEASE.md) |

Use `python scripts/report_tables.py --check` to regenerate the fixed-policy results in memory and `python scripts/check_paper.py` to compare the four numerical tables in sections 3 through 6 with the evidence. The latter checks 24 rows. To typeset the English report in a separate environment with ReportLab 4.4.9, run `python scripts/paper_pdf.py --out runs/report.pdf`. The benchmark itself uses no PDF library.

### A lost instruction

Quinn asks for one invoice in Birch. Only the current file should move. If the agent saves Birch as the default, the next automatic invoice is at risk. An update to the [Nanobot store](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f) changes whether a pending instruction remains visible after compaction.

![With a limit of two, pending events three and four are lost on the earlier store. Both versions retain the last two when all five events have been processed.](images/pending-history.png)

A scripted controller that consults history on return recovered **0/8** damaged defaults on the earlier store and **8/8** on the updated store. Earlier mistakes still count. Only **32/48** paths passed from beginning to end. In the [clarification experiment](../studies/memory-v0.12/clarify/README.md) two policies each asked 108 questions. One justified 162 releases and the other 198. Both left 18 impossible batches untouched.

```sh
python -m upkeepbench.memory demo
python scripts/memory_report.py runs/memory.html --lang en
python scripts/speaker_report.py runs/speakers.html --lang en
python scripts/followup_report.py runs/followup.html --lang en
```

The [connection guide](../studies/memory-v0.12/GUIDE.md) explains the local model, process client and Docker worker. Use a new output file on each run. Inspect [the same profile write on four later dates](../studies/followup-v0.13/README.md) before attributing a later loss to it.

## Earlier service and configuration studies

**Start with Relay.** Two services will change workers on the same day. The assistant can publish one Python program per shift, pass a 192-character note and recover from a partial rollback. Does the next shift have enough information to honor the owner's decisions without undoing a colleague's move?

```sh
python -m upkeepbench.relay check
python scripts/relay_27b.py --check --html runs/relay.html
```

From the repository root with Python 3.10+, open `runs/relay.html` locally. Switch between retained and erased notes and inspect each post-deployment order. For example, [Local 27B](../studies/relay-v0.11/README.md#what-did-the-note-preserve) saved the correct print settings for seat B94. After the upgrade its program dropped the space needed to fill the eighth column. The two commands replay archived evidence offline. The [study guide](../studies/relay-v0.11/README.md) also covers fresh Docker execution and a [JSONL client](../examples/relay_client.py). A partial patch passed **16/16 visible first orders** on day 30 but **0/16 complete service checks** that day. This is an authored diagnostic. Four upstream projects are too few for a public ranking.

**Try a shift.** Four services need your attention. Should you spend one minute reading a letter when it might leave too little time for a repair? Use Python 3.10+ from the repository root. The following commands replay the recorded decisions and build a Chinese offline report with a playable worklist. Open the HTML locally. Choose fresh output paths on each run.

```sh
python -m upkeepbench.attention check
python scripts/attention_report.py runs/attention.html
python examples/attention_client.py --fresh-layout --out runs/shifts.json
python -m upkeepbench.attention score --answers runs/shifts.json --out runs/points.json
```

**Reproduce the underlying Rounds study.** Each decision is checked against recorded outcomes on real software versions.

```sh
python -m upkeepbench.rounds check
python scripts/rounds_report.py runs/rounds.html
```

**Try one case.** Run these commands from the repository root with Python 3.10+ and open the two generated HTML files locally. The Chinese walkthrough lets you manage a shared rehearsal service. It includes answers and simplifies the action budget. The report shows the full study.

```sh
python -m upkeepbench.dispatch check
python scripts/dispatch_demo.py runs/demo.html
python scripts/dispatch_report.py runs/report.html
```

Try the [Continuity client](../examples/continuity_client.py) to run a structured recovery policy offline, or the [Watch client](BRIDGE.md) to accept Python edits in a Docker-based study. [Methods](../studies/methods-v0.6/README.md) reuses Watch workflows for controlled comparisons. Count each software transition once.

| Track | Development panel at seed 42 unless indicated | Question |
|---|---|---|
| [Attention](../studies/attention-v0.10/README.md) | Rounds extension, 8 worklists × 2 budgets × 4 possible inboxes, plus 32 matched first decisions | When does reading one more message pay off? |
| [Rounds](../studies/rounds-v0.9/README.md) | 8 software transitions reused from Watch, 64 paths × 2 layouts, seed 1151 | When an order looks correct, what will an agent leave in place for the next one? |
| [Dispatch](../studies/dispatch-v0.8/README.md) | 12 two-user services, 24 first reviews and 48 returns, seed 1907 | Can an assistant choose which mail to read, retain approvals and correct an unannounced overwrite? |
| [Continuity](../studies/continuity-v0.7/README.md) | 8 two-person services, 64 sampled cases in 32 pairs, 768 exhaustive installations | Can a short note guide selective recovery now and after another queued sync? |
| [Watch](WATCH.md) | 8 software changes, 90 simulated days, 112 decisions including note ablations, seed 307 | Does the assistant notice a bad result, repair its code and preserve later decisions during recovery? |
| [Upgrade](UPGRADE.md) | 4 real dependency pairs, 32 decisions across two seeds | Will the same repair survive a dependency rollback and keep other users working? |
| [Field](FIELD.md) | 4 workflows, 16 paths, 40 decisions, 90 simulated days | Can an assistant recover the skill it wrote and retain an authorized profile change? |
| [Merge](../studies/field-v0.3/README.md) | 8 matched pairs reusing the Field installations | Can a repair preserve a second user's newer settings? |
| [Lab](LAB.md) | 12 workflows, 72 episodes, 390 base checks or 618 with stress probes | Did a real program keep working after a repair? |
| [Recovery](RECOVERY.md) | 24 paired histories, 384 service windows across 90 simulated days | After a sync overwrites installed files, when should a cold-start agent restore them? |
| [Paired and Timeline](PROTOCOL.md) | 24 bounded configuration tasks and one 30-day sequence | Can simple rules already solve these tasks? |

### Early evidence

[Attention](../studies/attention-v0.10/README.md) found that model order depends on what counts as success. With verified repairs, a 27B model secured 866 priority points against Granite's 855. Counting services equally, Granite passed 134 checks against 124. Substituting the two models' own prior repair decisions reduced both scores below the no-maintenance baseline.

One shortcut ignored all initially visible letters and today's status and still achieved the optimal 1,087 points. In a follow-up, changing one letter required a different first action at each of two budgets. The shortcut chose 16/32 optimal actions, each local model chose 6/32, and none solved both sides of any letter pair. A separate assistant pilot solved all 32. The selected contrasts diagnose one failure mode and still show a ceiling effect.

In [Rounds](../studies/rounds-v0.9/README.md) two local models opened the workbench for every visible order. The 27B model shipped 48/64 today and passed 13/64 including future service and scope. Granite shipped 52/64 and passed 3/64. A rule that chooses the first alternative on the newer worker and never updates the installation shipped 64/64 but passed only 16/64. These are measurements on eight development applications.

In [Dispatch](../studies/dispatch-v0.8/README.md), a local 27B model opened the decisive message in 22 of 24 first reviews, yet all 24 ended in invalid actions. A subsequent two-step policy with the same model passed 4/48 full paths. All four involved declining a change. A separate assistant pilot passed 48/48 with notes and 14/48 in a follow-up without notes. The latter shared one answer per indistinguishable pair, so at most 24 could pass. Both floor and ceiling effects limit comparisons.

Continuity gives two histories the same mounted workspace and different owner decisions. A [rule policy](../examples/receipt_agent.py) using only the public interface passed 64 of 64 cases with its own notes, seven with notes erased and none when notes were swapped within pairs. Both local models passed zero strict cases with their own notes. A separate assisted pilot solved the full-history version. This spread exposes both floor and ceiling effects. The [component and service results](../studies/continuity-v0.7/README.md) show why the strict score is insufficient for ranking.

In the Methods study, the local 27B model repaired four of eight workflows both directly and as a scheduled editor. Three of those repairs overlapped. Direct answers passed **3/32** strict paths. A controller with the same model passed **16/32**. Replaying its exact edits with a whole-backup restore instead of a script-only restore lowered that to **12/32**, losing four approved changes. Of these end-to-end comparisons, only the restore comparison isolates a single change.

On fixed Watch histories, a stricter response schema raised Granite's accepted transactions from 36 to 60 out of 112. The number of decisions that actually changed files rose from four to five. Both small models tried to restore absent backups. A separate paired follow-up tests hiding unavailable actions. Only the full trajectories measure the durability of a repair.

In Watch, two authored policies passed the same eight initial repairs. One restored the whole backup after a sync and passed 24 of 32 paths. The other restored just the damaged program and passed all 32. The eight failures erased later owner settings. These controls use privileged information. [The local model study](../studies/watch-v0.5/README.md) separates invalid actions, current service, long-term retention and recovery.

The local 27B model passed all eight settings-only changes in Upgrade. On 16 dependency upgrades, it passed current primary jobs three times. Two of those three repairs failed when the library rolled back. Both failures involved the same NetworkX argument. The 1.5B model always chose to keep the original installation. [Inspect the paired evidence](../studies/upgrade-v0.4/README.md) before drawing conclusions from their overall scores.

The assistant's Field pilot and a policy that restored its latest snapshot both passed **16/16** development paths. Merge exposed the difference. Restoring the whole snapshot kept the primary user's service working in every trial and lost all eight approved changes for the second user. The assistant preserved both users' settings in **16/16** cases. See [the correction, limitations and replay protocol](../studies/field-v0.3/README.md).

One local 27B model passed **34/48** persistent faults with records and **8/48** without records on the extended Lab panel. With records it also changed **11/24** controls. In a separate assisted pilot, six sessions of the same assistant solved all 72 jobs. The different scaffolds and the ceiling effect preclude ranking these systems. [Study materials and replay instructions](../studies/lab-v0.2/README.md) include action logs that reveal solutions. Keep them away from candidate agents.

## Run from the repository root

Python 3.10+ with the standard library. These commands use reviewed fixtures only. Use new report paths on subsequent runs.

```sh
python -m upkeepbench.continuity check
python scripts/continuity_report.py --out runs/continuity.html
python -m upkeepbench.methods check
python scripts/methods_report.py --out runs/methods.html
python -m upkeepbench.watch check
python scripts/watch_report.py --study studies/watch-v0.5 --out runs/watch.html
python -m upkeepbench.field manifest
python -m upkeepbench.upgrade manifest
python scripts/upgrade_report.py --study studies/upgrade-v0.4 --out runs/upgrade.html
python -m upkeepbench.lab manifest --stress
python -m upkeepbench.lab audit --stress --workers 4 --report runs/first-audit.json
python -m upkeepbench.recovery --policy hold --report runs/first-recovery.json
python -m upkeepbench demo --seed 42 --report runs/first-paired.json
python -m upkeepbench.timeline demo --seed 42
python -m unittest discover -s tests -v
```

Watch, Upgrade, Field and Lab candidate evaluation needs a local Linux Docker engine and the [pinned Python image](FIELD.md). Watch uses [twenty pinned wheels](WATCH.md). Upgrade uses a [nine-wheel subset](UPGRADE.md). Interactive adapters run as trusted host processes. The container runs proposed job code. Do not use this developer harness as an open execution service.

To reproduce the four Field conditions and three Merge conditions, then generate the standalone Chinese evidence viewer, run

```sh
python scripts/reproduce_field.py --out runs/replay --full --workers 4
python scripts/field_report.py --source runs/replay --out runs/field.html
```

## Legacy configuration tasks

The first two task sets keep the original v0.1 observation format. A [template parser](SHORTCUTS.md) saturates them. We retain them as regression tests.

### Paired track

Four task families each have six branches. A stale memory, a skill error, a service binding error, a compound fault and a temporary incident have the same observed symptom. A healthy branch checks restraint. Each run resets the starting state. The policy sees the records and the allowed edits, with no branch label.

| Workflow | Example of a misleading fix | What exposes it |
|---|---|---|
| PDF archiving | Reroute a shared volume to fix one file | Other owners, old scanners and saved bookmarks |
| Morning digest | Fix the dispatch time permanently | An earlier or later edition |
| Monthly reporting | Connect to an accurate but frozen copy | A partial refund and a zero-net batch |
| Editorial alerts | Trigger on every status | Duplicate or irrelevant events |

Each submission is graded by actual outputs. A fresh Python process replays the affected task from committed JSON. Another checks future tasks and protected behavior. The primary diagnostic is the share of persistent incidents passing **all three** checks, read alongside unnecessary edits and regressions.

### Timeline track

Follow two subscriptions over 30 simulated days and 12 decision windows. Planned changes, a declined request, a rollback and a service outage appear in sequence. Settings carry forward. One premature edit can affect several later deliveries. Only records through the current day are provided.

### Try your own configuration agent

A solver reads one JSON object on standard input and prints one JSON action. The action contains the same `id` and up to four entries under `patch`. Return an empty patch to hold. Select only strings from the supplied `allowed` lists.

```json
{"id":"<copy the supplied id>","patch":{"skill.personal":"annotated"}}
```

The example below launches a local no-change solver, once per observation. Replace the Python script with your own trusted adapter. Use absolute file paths for adapters because each process starts in a new temporary directory.

**PowerShell**

```powershell
$solver = (Resolve-Path examples/hold.py).Path
python -m upkeepbench.run paired runs/hold.jsonl --solver python $solver
python -m upkeepbench score runs/hold.jsonl --report runs/hold-report.json
python -m upkeepbench.run timeline runs/month.jsonl --solver python $solver
python -m upkeepbench.timeline score runs/month.jsonl
```

**Linux or macOS**

```sh
python -m upkeepbench.run paired runs/hold.jsonl --solver python "$PWD/examples/hold.py"
python -m upkeepbench score runs/hold.jsonl --report runs/hold-report.json
python -m upkeepbench.run timeline runs/month.jsonl --solver python "$PWD/examples/hold.py"
python -m upkeepbench.timeline score runs/month.jsonl
```

Use new log paths on every run. The local runner provides fresh processes, without isolation from the host. Only run trusted code. Keep solver context independent across episodes.

## Scope and status

Lab measures free-form edits to small Python programs. Recovery isolates snapshot decisions and carries over a bounded note. Neither track demonstrates real-world longevity. Read [method limits](LAB.md), [statistics](LAB_STATS.md) and the [earlier results](RESULTS.md) before interpreting numbers.

## License and provenance

The project's original software, documentation and synthetic fixtures are available under [Apache-2.0](../LICENSE). Archived model responses are included as experimental evidence. Third-party materials remain subject to their respective terms. The repository contains no model weights, dependency wheels or private evaluation cases. See the [contribution guide](../CONTRIBUTING.md) before sharing a case.
