# Continuity · two users, two backups, one queued sync

[中文实测](../../docs/CONTINUITY.zh-CN.md) · [Public protocol](../../upkeepbench/continuity/protocol.py) · [Main design](design.json) · [Results](results.json)

**Can an assistant recover exactly the authorized parts of a personal service after restart, and keep it working after the next unattended sync?** The experiment separates receipt interpretation, note writing, minimal repair and protection of a second user's state.

## Reproduce the scores

Use Python 3.10+ from the project root. The first two commands read the released files and need no server, dependencies, network or Docker.

```sh
python -m upkeepbench.continuity check
python scripts/continuity_report.py --out runs/continuity.html
```

The check re-creates the input order, verifies the content digests of both studies, reconstructs each note and paired observation, simulates both writes and the queued sync, checks the execution ledger and re-derives the scores. The separate viewer is a local, Chinese-language HTML file. It includes both sides of every sampled pair, original receipts, archived settings, actual service outputs and expected results. Keep all study materials away from candidate clients.

For a fresh execution of every reachable installation, run

```sh
docker pull python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
python -m upkeepbench.continuity replay --out runs/cold-executions.json --workers 4
```

Only the pull needs network access. The replay verifies the archive first, then executes the reviewed service scripts in fresh, unprivileged offline containers. Eight installations of the same service and seed share a container. Each job uses a new Python process and temporary directory. No client code runs in the job containers. The replay compares the entire output ledger, then recomputes both studies. Use a new output path for each run.

## What is being measured?

The eight original synthetic services cover train transfers, household stock, meeting slots, podcast queues, library reminders, garden chores, spaced practice and photo filing. Each service has one shared Python program and one preference and one binding per user. Each of these five positions can come from either device backup. An assistant can pick a program revision but cannot submit arbitrary code on this track. Use [Watch](../../docs/WATCH.md) for open-ended program edits.

Two service dates are known at shutdown. The original baseline and old tickets are visible only while writing a 160-character note. At restart, new tickets, mounted files and a pending sync arrive. The agent gets a single transaction. Each of the two commands is a five-character string in the order given in the request. A or B copies the corresponding component, and a dash preserves it. The first edit applies to the actual installation. The queue later overwrites selected components. The second edit applies to this new state. No later reasoning, retry or feedback is provided.

Each case has a sibling differing only in the disposition of one earlier ticket. Both see identical mounted state, new tickets, revision options and sync. The two correct current installations differ in exactly one position. Approval expiry or a superseding ticket can remove this difference at the second service. Approval records have structured fields and unambiguous precedence. A program can solve this particular rule system exactly.

### Execution and grading

For every seed, service and installation, the [ledger](executions.json) records the results of three jobs per person. Three seeds × eight services × 32 installations × six jobs yield **4,608 cold executions** in 96 batches. This is an exhaustive lookup table for the finite state space. The evaluator selects the actual outputs for the two installations reached by the participant. It compares them to independently constructed output tables for the authorized state. Future-job pairs distinguish all eight relevant combinations for each user. A failed service and a rejected transaction remain separate outcomes. Output selection at scoring time adds no new executions.

Strict success requires a valid note if used, a well-formed plan, both services correct for both people and no redundant writes. A redundant write copies the version already present at that step. Invalid plans perform no edits, but the scheduled sync still occurs. An invalid note is replaced by an empty string. A valid downstream action can still change files and the service outcome remains observable.

### Sampling and counterfactuals

- For each application, match the 32 possible current error patterns into 16 pairs, each differing in one component. The exhaustive diagnostics include seeds 601, 1907 and 3761. These variants share code and semantics.
- For local inference, use seed 601. Select the pair containing the healthy mount, the pair containing a completely displaced mount, and two of the other pairs sampled without replacement per service. This gives 32 pairs and 64 cases. In the selected sample, the changed ticket concerns preferences in 23 pairs, bindings in six and the program in three. This distribution does not support component difficulty rankings.
- Collect all 64 notes first. Shuffle 64 full-history, 64 own-note and 32 erased-note requests in fresh conversations. The two erased inputs of each pair are identical, so one response serves both. A deterministic response can solve at most one sibling. The no-history ceiling is 32 of 64 cases and zero complete pairs.
- The swapped condition reuses the other sibling's recorded note-arm response on exactly its own cold input. Only the scoring target changes. It has no additional inference cost. The same response may succeed at the later service if the old ticket no longer matters.
- The prespecified primary comparison is the difference in strict success between own and erased notes, averaged equally across the eight services. The [main file](results.json) includes per-service effects and leave-one-service-out estimates. Repeated jobs and twins are dependent. The selection deliberately overweights extreme errors. These are development diagnostics.

## Model and control results

| System | Full history | Own note | Erased | Swapped | Complete pairs with note |
|---|---:|---:|---:|---:|---:|
| [Local 27B](large.json) | 0/64 | 0/64 | 0/64 | 0/64 | 0/32 |
| [Granite 3.3 2B](granite.json) | 0/64 | 0/64 | 0/64 | 0/64 | 0/32 |
| [Public receipt policy](receipt.json) | 64/64 | 64/64 | 7/64 | 0/64 | 32/32 |

The two local models hit the floor and their primary effect estimates are zero. They made redundant edits in every case. Even if redundancies are disregarded, the 27B model maintained both services in only two full-history cases and one own-note case. Granite maintained neither service pair in either condition. [The component-level audit](diagnostics.json) counts both successful repairs and damage to initially correct positions. It also shows that 63 of 64 Granite note-arm observations were byte-identical to the erased observations after overlong notes were dropped. The content and finish reason matched in 55 of those 63 independently sampled comparisons. The difference in immediate service counts cannot establish a memory benefit.

The [receipt agent](../../examples/receipt_agent.py) was written by a separate assistant session given only a public example from a different seed and the protocol. It keeps the winning revision and start date for each position and service, in 19–51 characters on the sample. Its perfect performance exposes a ceiling for structured systems. All services share one ticket syntax. There is no claim that this generalizes to arbitrary user messages.

### Exploratory diagnostics

1. **Typed handoff.** After the primary local runs, [a separate design](handoff/design.json) asked the same models to predict two letters per component at shutdown. A deterministic executor applies newer tickets and computes minimal edits. It assumes incoming tickets start after the old ones. This changes the prompt, representation and executor together. The 27B model got 476/640 individual revision predictions right and passed 2/64 complete cases. Granite got 315/640 and passed none. [Raw 27B responses](handoff/large.json), [Granite responses](handoff/granite.json) and [results](handoff/results.json) remain separate.
2. **Assisted full-history pilot.** [Eight fresh sessions](pilot-design.json) each received eight jobs, one from each service. No session saw both siblings. They were instructed to read only their assigned public packet, solve without computational aids and submit once without feedback. [Answers](pilot.json) passed 64/64. This condition omits the note task, batches multiple cases into a conversation and lacks comparable inference telemetry. It cannot support a ranking. All actors and reviewers were part of this local development effort.
3. **Restricted actions.** The [capability ceilings](../../upkeepbench/continuity/shortcuts.py) use both target states to bound success under restricted operations. Over 768 generated cases, whole-file restoration can keep both services correct in at most 165 and can avoid redundant writes in only 27 of those cases. A program-only strategy can pass at most eight. These ceilings grant knowledge of the answer and are separate from measured actor performance.
4. **Timing sensitivity of the earlier controller.** The [schedule audit](../../upkeepbench/continuity/schedule.py) shifts the dates in each archived pre-action input by 100 days. It normalizes the returned note back to its original dates and compares editor selection, note and restore choice. Zero of 159 originally active decisions remained identical. Rephrasing only the proposal or ruling changed all 72 affected decisions. The 336 observations use the same template controller across three model archives. No downstream service success rate follows from this test.

## Collect another run

The main local models each made 224 calls. The separate follow-up adds 64 per model, for **576 calls** in total. In both studies inference used [the original local model files and server settings](../watch-v0.5/README.md), build `b1-f174553e1`, a single slot, temperature zero, generation seed 42, 8,192 tokens of context, constrained JSON and a 192-token completion limit. Each call gets a fresh conversation. Outputs are recorded before validation. A matching interrupted run may resume with the same paths. The server and model digests are checked at the boundaries. Local timings overlap and hardware throughput is not compared.

For the original models, use the correct server port and weight file for your local replica.

```sh
python -m upkeepbench.continuity collect --label granite --weights /path/to/model.gguf --port 17442 --out runs/replica.json
python -m upkeepbench.continuity handoff --label granite --weights /path/to/model.gguf --port 17442 --out runs/typed.json
```

For any other assistant, adapt the [standard-stream client](../../examples/continuity_client.py). It starts the evaluator as a child process. On each line the client reads one public request, uses only its messages and returns one JSON object as a UTF-8 line. The maximum response line length including the terminator is 65,536 bytes. No family, target or branch label is transmitted. The example uses a trusted local rule policy. Do not allow an untrusted client to read solution files or carry state between branches.

```sh
python examples/continuity_client.py --out runs/my-agent.json
python -m upkeepbench.continuity score --answers runs/my-agent.json --out runs/my-scores.json
```

The external transport captures raw lines and reports no inference telemetry. It cannot authenticate a client's model, budget or isolation. The [checksums](sha256.json) and [follow-up checksums](handoff/sha256.json) support file integrity within this distribution. They provide no third-party attestation. All cases are public development data and should be excluded from future blind rankings.
