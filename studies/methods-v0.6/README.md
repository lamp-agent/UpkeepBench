# Where does maintenance fail?

[Watch protocol](../../docs/WATCH.md) · [Chinese findings](../../docs/METHODS.zh-CN.md) · [Connect a new agent](../../docs/BRIDGE.md)

This is a local development study on eight software transitions. Each starts with a working installation, a synthetic user history and real package versions. One development panel supplies **all** the comparisons below. These experiments do not expand the set of software projects.

The archive adds 837 local model calls across three experiments, with 448 format completions, 320 availability completions and 69 editor calls. The scoring ledger contains 324 distinct container batches with 1,844 individual executions. Collection-time feedback, bridge smoke tests and earlier Watch studies are outside this execution count.

## Check the archive

From the project root, using the Python standard library, run

```sh
python -m upkeepbench.methods check
python scripts/methods_report.py --out runs/methods.html
```

The offline check verifies [file checksums](sha256.json), reconstructs the original observations and editor requests, reapplies the transactions and grades the [recorded service outcomes](evidence.json). It checks every entry was consumed. The report is an offline Chinese viewer of [the results](results.json). It shows the four paths of each workflow, the earliest failed gate, service status, repair eligibility and the two paired format experiments.

To rerun the Python jobs, first provision the pinned image and wheels as described in [Watch](../../docs/WATCH.md). Then run

```sh
python -m upkeepbench.methods replay --out runs/methods-fresh.json --workers 4
```

This command executes the saved programs in fresh offline containers, once per distinct batch of installed files, package version, workflow and requests. It compares both the scores and the complete normalized ledger. It performs no model calls. Review candidate programs and environment requirements first. Use new output paths.

## Fixed histories

The [format plan](format-design.json) was written before the new responses. Neither this plan nor the [controller plan](system-design.json) was externally registered. On each decision from the [Watch study](../watch-v0.5/README.md) we reconstructed the files, note, backup and exact inference request from the original trace. Both arms generated a new answer. Only the response format changed. The starting arm alternated within each workflow. Neither response affected later inputs.

| Model | Paired observations | JSON accepted | Schema accepted | Gained / lost | Decisions changing files, JSON / schema | Accepted after deduplication |
|---|---:|---:|---:|---:|---:|---|
| [Qwen2.5-Coder 1.5B](coder.json) | 112 | 35 | 40 | 9 / 4 | 0 / 0 | 16 → 15 of 68 |
| [Granite 3.3 2B](granite.json) | 112 | 36 | 60 | 30 / 6 | 4 / 5 | 32 → 44 of 83 |

Acceptance requires a complete generation and a valid Watch transaction. A valid empty action list can preserve files or replace a note. Acceptance alone gives no credit for service. The first-occurrence analysis collapses repeated input hashes within each model. It changes the weighting of branches and workflows. There were only **82** and **92** exact repeats of the original direct outputs in the two new JSON arms, respectively, counting the content and finish reason. Equal prompt token counts across the two arms of all 224 pairs do not imply deterministic inference.

All 124 rejections under the full schema involved unavailable backups. This motivated the separate [availability follow-up](availability-design.json) on the **same** development histories. We tested all 80 observations without backup per model, including ones where the earlier answer was already valid. We generated two new completions for each, alternating the order. The dynamic arm removed just the two restore operations from the schema. The submitted user message and system prompt were identical. See the [Coder](coder-availability.json) and [Granite](granite-availability.json) traces. We added a post hoc check of edits at the four no-change decisions per workflow after seeing the new behavior. Rejections count separately from valid restraint.

## End-to-end systems

| Local 27B configuration | Unique model calls | Repaired | Both profile settings correct | Strict paths | Final service | Eligible recoveries |
|---|---:|---:|---:|---:|---:|---:|
| Direct | 112 | 4/8 | 1/8 | 3/32 | 5/32 | 0/5 |
| Controller, whole backup | shared 21 | 4/8 | 8/8 | 12/32 | 12/32 | 4/8 |
| Controller, script only | shared 21 | 4/8 | 8/8 | 16/32 | 16/32 | 8/8 |

Both smaller systems made 24 editor calls each, repaired 0/8 workflows and passed 0/32 paths with either restore policy. Their direct scores were also 0/32. They had no eligible recoveries. In the 27B comparison, restoring the script alone gained four paths over the whole backup. All four had an approved settings change followed by displacement of a working script. Whole restoration lost the later settings.

The direct arm is the existing Watch archive. A new [template-specific controller](../../upkeepbench/methods/controller.py) reads the public message, compares the service receipts, saves proposals and decisions to the ordinary 600-character note, and dispatches a model editor. Each mismatch on days 8 and 9 can trigger a code edit. On day 42, only a retained approval triggers the settings editor. A masked note cannot supply approval. The day 60 rule restores the script only when it differs from the day 9 backup. Other deterministic decisions have zero inference cost.

There is no lookup of target settings, reference patches, hidden probes or branch labels by the controller. A specialized editor receives the same user content and a shorter role instruction. Code editing uses a constrained list of exact replacements. Settings editing returns both JSON objects. Truncation, invalid outputs and ambiguous replacements consume the attempt. There are no model retries. The [Coder](coder-system.json), [Granite](granite-system.json) and [27B](large-system.json) archives preserve both the raw editor calls and the translated decisions. The model label and build follow the [original provenance notes](../watch-v0.5/README.md).

Changing direct to selective changes several things at once, including the number of model calls. For a narrower comparison we replayed the **identical** editor outputs, changing only the scope of restoration from selective to whole. The whole condition adds no unique inference. It restores the settings along with the program. The primary endpoint is the same Watch strict path. Correct service at day 90 cannot erase an earlier failed gate.

We report the paired difference in the fraction of strict paths within each workflow, then average over workflows. The `contrasts` section records gains and losses, affected branches, earlier failures and the range when omitting one workflow at a time. A workflow contributes four correlated paths. The eight purposively selected workflows do not justify a population confidence interval or a model ranking. Recovery denominators depend on earlier performance and differ across systems.

## Transfer diagnostic

Four of four eligible direct 27B repairs and four of four eligible controller repairs passed. Three workflows overlap. The direct system repaired Markdown, the controller repaired labels, and both repaired clippings, albums and plugins. The respective target sets contained 62 and 52 distinct requests absent from the original workflows. The eight reference controls covered 146 new requests. The two systems' denominators overlap and should not be summed.

[The transfer plan](transfer-design.json) was added during collection. For each day 9 installation that passed both versions, original settings and protected services, copy only the saved skill into the same generator at seeds 1319 and 2237. Supply each target's settings. Test both profiles and both real package versions with all primary and protected jobs. One failed check fails the workflow. An ineligible repair contributes no transfer observation. The reference is an authored positive control. Whole and selective share the same day 9 skill and are counted once. No proposal, approval or recovery decision is made in this diagnostic.

## Inference replication

Use the local server configuration and exact weights listed in [Watch](../watch-v0.5/README.md). For a server running the matching Coder weights, for example, use

```sh
python -m upkeepbench.methods format --label coder --port 17435 --weights /path/to/model.gguf --out runs/new-pairs.json
python -m upkeepbench.methods availability --label coder --port 17435 --weights /path/to/model.gguf --out runs/new-followup.json
python -m upkeepbench.methods system --label coder --port 17435 --weights /path/to/model.gguf --out runs/new-system.json
python -m upkeepbench.watch score --answers runs/new-system.json --out runs/new-score.json
```

The same commands support `granite`. Only the system command also accepts `large`. The solver sees one fresh context per call, temperature 0, seed 42, an 8,192-token context and a maximum of 1,024 completion tokens. The role prompts, schema, ordering and study archives determine the request hashes. Run times on the shared machine overlap. They are not speed comparisons. Reissuing the same command after a transport interruption reuses recorded replies only for a matching partial collection and request. A completed archive cannot be overwritten.

The replication commands target the archived study design. To try a different model, use the [general client](../../docs/BRIDGE.md). Treat labels and usage from third-party clients as self-reported. Local hashes detect changes relative to this distribution. They provide no independent timestamp or proof of model authorship.
