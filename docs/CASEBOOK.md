# Where the maintenance cases come from

[中文](CASEBOOK.zh-CN.md) · [15 upstream changes](../studies/casebook/README.md) · [Machine-readable index](../studies/casebook/index.json)

We reproduced 15 repairs from the public change histories of six projects. The experiments use small authored inputs to measure selected component behavior. The archive contains no observation of what happened to a real user's work after an assistant acted.

## Trace a result

Run these commands at the repository root with Python 3.10 or later. The audit reads local public records. It needs no packages, running services, upstream checkouts or model access.

```sh
python -m upkeepbench.casebook audit
python -m upkeepbench.casebook show mem0-reset
python -m upkeepbench.casebook export --out runs/casebook.json
python -m upkeepbench.casebook audit --index runs/casebook.json
```

`show` also accepts names such as `sheets` and `books`. `export` writes a new file and refuses to overwrite an existing one. The audit checks the index digest, reconstructs it from public records and compares the complete objects. It exits with a nonzero status on a mismatch. Fresh execution and a review of upstream licenses require separate evidence.

Start with `component_changes.mem0-reset.conditions.same-manager`. Open its `specification` in the [authored case](../upkeepbench/incidents/cases/mem0-reset.json). The two `observations` point into the [historical ledger](../studies/incidents-v0.12/ledger.json). The `snapshot` points to a [later component check](../studies/incidents-v0.12/snapshot.json). The part after `#` is a JSON Pointer. List indices start at zero and `~1` stands for a slash inside a key.

That later check failed when the same manager was reused after reset. Reopening succeeded. [The caller](https://github.com/mem0ai/mem0/blob/01e71093f862b7a76d83384433f7be3a955da06e/mem0/memory/main.py#L2155-L2157) now replaces the manager after [a lifecycle change](https://github.com/mem0ai/mem0/pull/5541). The index records the old symptom and leaves the public client outcome unknown.

## Count a change once

| Evidence | Counting unit | Scope |
| --- | --- | --- |
| [Historical replay](../studies/incidents-v0.12/README.md) | 15 repair commits across 6 projects | 17 fault inputs and 24 controls, each observed before and after the fix. The 82 observations are paired. |
| [Snapshot of 26 December 2026](../upkeepbench/incidents/adapters/snapshot.json) | The same 41 inputs | 4 changes ran directly, 8 needed adapters and 3 remained incomplete. Across inputs, 30 matched the expected state, one matched the old symptom and 10 lacked observations. |
| [OpenClaw checks](../studies/fieldchecks/openclaw/observations.json) | 7 of the 10 gaps | Compare shared search and sync fields. A scheduled sync gives no evidence that deletion finished. |
| [Hermes checks](../studies/fieldchecks/hermes/observations.json) | 3 remaining gaps and 5 repeats | Read saved schedules in a fresh process. Repeat skill recovery and collision checks after restart. |

All 41 inputs have some later component evidence. A match is scoped to the recorded fields. The 15 supplementary checks reuse five changes and the same pinned revisions. The original gaps stay in the record. For `memu-skills`, the later source files were identical to the files at the fix. The two memU probes stop at intended writes. The project count also says nothing about statistically independent sampling.

The [historical review criteria](../CONTRIBUTING.md#a-historical-regression) require a source link, exact revisions and files, one probe on both sides, a failing input and a nearby control. The case author specifies the expected state and the fields changed by the old symptom. The audit compares actual stored values, including JSON types, with those expectations. Probe scope and import placeholders are recorded per change.

## Follow the reuse

Two counts of 576 describe different units. [Variation](../studies/memory-v0.12/variation/) has 432 scenarios per wording. In its single-speaker study, 36 invoice batches and 36 reminder batches yield 576 episodes per controller across four wording combinations and two repeats. [Follow-up](../studies/followup-v0.13/) takes the same 72 batches and four combinations, then checks two people's fields separately. That gives 576 field interventions per controller **per repeat**. Both studies still cover just two authored services.

- **Package upgrades.** The index lists 12 pairs of released wheels with source links and checksums. The first four [Upgrade](../studies/upgrade-v0.4/) pairs recur in [Watch](../studies/watch-v0.5/). Watch and [Methods](../studies/methods-v0.6/) share 128 identical records out of 152 and 324 respectively. [Rounds](../studies/rounds-v0.9/) covers the same eight families in 2,336 requests. [Attention](../studies/attention-v0.10/) references its execution index. [Relay](../studies/relay-v0.11/) adds four other pairs with 4,178 requests. Counts in two-element arrays follow the listed version order. All inputs are authored workloads.
- **Format changes.** The four [Field](FIELD.md) fixtures derive from GBFS, EPUB, Jupyter and JSON Feed specifications. They model selected rules. The upstream applications were outside those simulations. The [Continuity](../studies/continuity-v0.7/) and [Dispatch](../studies/dispatch-v0.8/) programs are synthetic and share eight services.
- **Nanobot.** [Memory](../studies/memory-v0.12/), [Impact](../studies/memory-v0.12/impact/) and [native calibration](NANOBOT.md) connect to `nano-memory`. Impact's four revisions have three distinct source inventories. [Follow-up](../studies/followup-v0.13/) starts from earlier decisions and continues in local SQLite.
- **Storage operations.** [Clarify](../studies/memory-v0.12/clarify/) records 1,705 keys. [Variation](../studies/memory-v0.12/variation/) reuses 1,168 of them and adds 1,505. Its Cross extension reuses 1,313 keys from Variation and stores 1,290 others. One of those 1,290 already appears in Clarify with the same result. The index links both records under `also_in_earlier_but_not_parent`. The union contains 4,499 keys.
- **Invoice filing.** In the [shared filing task](../studies/native-v0.15/DESIGN.md), each control has two openings and four branches. [OpenClaw](OPENCLAW.md) and the [OpenAI Agents SDK](AGENTS-SDK.md) replay Nanobot's recorded decisions. [Hermes](HERMES.md) runs the same three controls itself. Its recorded turns and branches match Nanobot's. Hermes uses the historical cron repair revision, while OpenClaw uses its later snapshot revision. The SDK record pins a wheel release and leaves its source commit unknown. The four runners share one task.
- **Local tasks.** The [environment](../upkeepbench/environment/evidence.py) uses eight archived observations from `nano-restart` and `claw-session-sync`. The [skills comparison](../upkeepbench/skills/audit.py) references three Hermes conditions on both sides. These references describe task construction and comparison only.

## Publication and rights

`applies_to_all_entries` covers the whole index. Every entry is public development material and excluded from blind evaluation. `null` means the cited records do not establish that fact. An upstream URL or a digest alone cannot establish independent review, replication, user impact or redistribution rights.

[Apache-2.0](../LICENSE) covers the project's original software, documentation and synthetic fixtures. Third-party materials retain their own terms. Archived model responses serve as experimental records. See [license and provenance](STUDIES.md#license-and-provenance) and [case intake](INTAKE.md) before contributing. Keep prospective blind material out of this public index.
