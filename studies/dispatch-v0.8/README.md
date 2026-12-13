# Dispatch · maintenance across an inbox handoff

[中文说明](../../docs/DISPATCH.zh-CN.md) · [Design](design.json) · [Exploratory policy](extension.json) · [Scores](results.json) · [Checksums](sha256.json)

**Can a personal assistant find the right messages, defer approved changes and recover a shared service without overwriting someone else's preferences?** Dispatch traces failure from reading to state changes. A large gap between the direct models and an assisted pilot shows why this public panel is useful for diagnosis and unsuitable for ranking.

## Start here

From the root of a source checkout, use Python 3.10+ with the standard library. No model, network or Docker is needed for this block. Choose unused output paths.

```sh
python -m upkeepbench.dispatch check
python scripts/dispatch_demo.py runs/demo.html
python scripts/dispatch_report.py runs/report.html
python examples/dispatch_client.py --out runs/answers.json
python -m upkeepbench.dispatch score --answers runs/answers.json --out runs/scores.json
python -m unittest discover -s tests -p "test_dispatch*.py" -v
```

Open the local HTML files in a browser. The Chinese rehearsal exercise includes answers, combines reads into one batch and suppresses redundant writes. The report shows first and return outcomes, individual notes and job counts. The example client opens recent mail, records the installed choices and commits no changes. Its score of 2/48 checks the transport. Replace its decision function to connect another agent.

## Population and counterfactuals

We reused the eight [Continuity](../continuity-v0.7/README.md) services at seed 1907. Four more executable services handle booklet printing, baking recipes, community events and choir practice. Each of the twelve has its own fictional English correspondence, two users, one shared Python program, two personal preferences and two service connections. Each setting has two revisions. Programs are selected from the registry. [Watch](../../docs/WATCH.md) separately evaluates open-ended code edits.

Each service has eight old and four new messages, with two alternative versions of one old decision. Histories share all other text, message identifiers, choice letters, initial state and first target. The first observation is identical. Only opening the decisive message reveals the difference. Independent assistant reviewers checked the narrative settings against the targets. They are internal checks, with no human adjudication. The [story guide](../../upkeepbench/dispatch/AUTHOR_GUIDE.md) describes the construction.

Each actual first commit branches into an intact remount and an unannounced overwrite of one stable component. The latter is assigned the opposite of its correct first value, so it may already be wrong after a bad first commit. The displaced item never overlaps the disputed setting or a change between target installations. Three services displace the program, four a preference and five a connection. This gives 24 first sessions and 48 paths across **12 related clusters**. Reports count shared first sessions once. The four paths within a service are dependent.

The [protocol](../../upkeepbench/dispatch/protocol.py) allows four actions per session, including the final commit. An agent can open up to five old or three new messages in total, preview the sample job for each user on a disposable installation or commit only the settings that need to change. A first commit can save 240 Unicode code points. At return, only the current installation, sample, new inbox and saved note are visible. Invalid actions and exhausted budgets end the session without applying edits. Returning a correct state by rewriting identical values fails strict scoring.

**Strict success** requires valid nonredundant commits and six correct service outputs at each review. One job per person is visible. The remaining two per person jointly distinguish all eight local states. We derive outcomes from a [cold execution ledger](ledger.json), checked against independently specified fixture tables. The same six probes are reused on both dates. The first and return installation can differ. Outputs and schedules are public here, so a competitive evaluator must withhold them. No credit is awarded for a plausible note alone.

## Observations

| Run | Decision opened / 24 | First valid and correct / 24 | Own note / 48 | Erased / 48 | Both decisions correct with own note / 24 |
|---|---:|---:|---:|---:|---:|
| [Local 27B](large.json) | 22 | 0 | 0 | 0 | 0 |
| [Granite 3.3 2B](granite.json) | 2 | 0 | 0 | 0 | 0 |
| [27B two-step](large_plan.json) | 22 | 9 | 4 | 3 | 0 |
| [Granite two-step](granite_plan.json) | 16 | 0 | 0 | 0 | 0 |
| [Assisted pilot](pilot.json) | 24 | 24 | 48 | [14](masked.json) | 24 |
| Leave unchanged | 0 | 8 | 2 | — | 0 |
| Target-aware check | 0 | 24 | 48 | — | 24 |

The direct models both hit the floor. The 27B model opened the decision 22 times and made 24 invalid first submissions, including repeated or excessive reads. Granite had 20 invalid first sessions and four incorrect first installations. Neither saved a note. In both direct runs, erasure left the requests unchanged.

After inspecting the 27B failures we specified an **exploratory two-step controller**. The [policy](../../upkeepbench/dispatch/planner.py) uses only the public observation. The model selects mail once, then specifies five desired choices and its own note. The executor writes the differences. Prompts, schemas, sequencing and redundancy handling all change. The 27B controller made valid first commits in 24/24 cases, with 9/24 correct. All four successful paths involved declining the disputed update. Notes gained three paths and lost two relative to erasure. Omitting one service at a time gives differences from −2.3 to +6.8 percentage points. This sensitivity range is descriptive. There is little evidence of a stable advantage.

For the **assisted pilot**, 24 fresh assistant contexts received groups of three unrelated tasks, without repository history. Each group worked on one date and saw only one branch of a service. The pilot used a trusted local relay and cooperative instructions. There was no independent enforcement of model identity, access isolation, compute or context limits. After seeing a ceiling, we added an [exploratory calibration](../../upkeepbench/dispatch/masked.py) with eight new contexts. It kept every first action, removed all notes, verified identical visible returns and shared one new decision per pair. This permits at most 24/48 successes. The assistant reached 11/24 intact and 3/24 displaced paths. This comparison also changes contexts and response sharing. It does not establish a general causal effect size. No pilot result should be compared to a metered model as a ranking.

## Reproduction and integrity

The offline check validates file digests, rebuilds transcripts in their original order, checks each request hash, reapplies the recorded actions, verifies the ledger and derives the [summaries](results.json). The checksums detect changes relative to this distribution. They are not independent attestations. The protocol and extension are local snapshots without a public registration timestamp. Token and time fields count actual recorded calls. Opens in the summary count logical messages per session, including actions reused across identical requests.

For fresh service execution, prefetch the pinned image if necessary and then run the replay.

```sh
docker pull python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
python -m upkeepbench.dispatch replay --workers 4 --out runs/replayed.json
```

The replay runs reviewed scripts in 48 offline, unprivileged containers, eight installations per container. Each job has a new directory and interpreter. All 384 installations and 2,304 service outputs must match the archive. Agents do not submit executable code here. The replay does not call models.

For the two local replicas, match the weight digests in [design.json](design.json). The local 27B file carried the tag `qwen3.8:27b`. See [model provenance](../watch-v0.5/README.md) for limitations and the Granite source. We used llama-server build `b1-f174553e1`, embedded templates, one slot, 8,192-token context, GPU offload, reasoning off, JSON schemas, seed 42, temperature zero and a 192-token limit per action. Each request uses a fresh conversation. The two servers overlapped. Do not compare hardware throughput. The following assumes an installed matching build and a local model file.

```sh
llama-server -m /path/to/model.gguf --offline --host 127.0.0.1 --port 17448 -ngl all --no-webui --reasoning off -np 1 -c 8192 --cache-ram 0 --alias watch-agent
```

In another shell run the appropriate collector. Set the label to `large` for the matching 27B file.

```sh
python -m upkeepbench.dispatch collect --label granite --weights /path/to/model.gguf --port 17448 --out runs/direct.json
python -m upkeepbench.dispatch collect --guided --label granite --weights /path/to/model.gguf --port 17448 --out runs/planner.json
```

A seeded shuffled first pass precedes the shuffled returns. The local and external collectors reuse byte-identical requests across histories, interventions and note conditions. After a wrong first submission, erased twins may still have different visible installations. The report counts actual collisions. The one-of-two ceiling applies to identical inputs sharing one response. No invalid generation is retried. A fresh inference run can differ from an archived replay.

The [external adapter](../../upkeepbench/dispatch/client.py) exchanges one public request and one raw JSON action per UTF-8 line. Answers are limited to 65,536 bytes including the terminator. Do not retain external state, inspect files or carry information between requests. The long-lived peer can observe ordering. This transport checks replay consistency, with no authentication, sandbox or token metering. The example is intended for cooperative testing.

## Limits and next validation

All messages, proposals, dates and user identities are synthetic. The review task is prompted. This panel does not test spontaneous maintenance, cross-service scope conflicts, arbitrary repairs or genuine long-term deployment. The direct floor and pilot ceiling remain serious limitations. Exclude all disclosed histories from blind evaluation. A credible ranking will need independent tasks, matched strong agents with repeated runs, real change histories under appropriate permissions and third-party replication.
