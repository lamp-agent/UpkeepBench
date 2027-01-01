# Checking a release

[UpkeepBench](../README.md) · [中文](RELEASE.zh-CN.md) · [Reproduction](REPRODUCTION.md) · [Case intake](INTAKE.md) · [Held-out evaluation](BLIND.md) · [Follow-up](VALIDATION.md)

The public development version includes the tasks, answers, software and evidence used in development. Anyone can check the published files and rerun the controls. A decision about v1.0 additionally needs an outside reproduction, a privately held evaluation, permission to use the material and observations after real maintenance events.

## What changed in 0.23.0.dev2

The public checks now compare related success rates with actual branch costs and check whether composite and component risks can agree under missing follow-up. A replay also checks for changed review records. These changes give the distribution a new `protocol_id`. Generate new receipts with the matching package. Keep older receipts with [their source](https://github.com/lamp-agent/UpkeepBench/tree/f075cb8518fd76e8c40da239f4258293025534ec).

The [invoice](../studies/native-v0.15/DESIGN.md), [order](../studies/autonomy-v0.16/DESIGN.md) and [weekly](../studies/joint-v0.20/DESIGN.md) experiments retain their original study identifiers, prompts, budgets, tasks and grading rules. Their archived replies are checked using those identifiers.

## Check a checkout or installation

Use a trusted commit or source archive. From its root with Python 3.10 or later, run

```sh
python -m upkeepbench.release check --source .
python -m upkeepbench.release status --source .
python -m upkeepbench.release status --source . --require-evidence
```

The first command checks the repository against the [inventory](../upkeepbench/release/protocol.json). The second lists outstanding work. The third intentionally exits **1** on the public checkout alone. A mismatch or unreadable input exits **2**. In a wheel installation use `python -I -m upkeepbench.release check` to check the installed engine. Add `--source PATH` to compare the wheel with the full source distribution at that path. A wheel by itself has no study archives or reviewer records.

| Identifier | What it covers |
|---|---|
| `protocol_id` | Installed Python sources, bundled tasks, tools, dependency lists and calibration data. Excludes publication tooling and the package version assignment. An edit to a scorer, model interface or service changes this value. |
| `release_id` | The entire inventory including the actual package version, publication tools, public evidence, examples, figures, tests, CI and guides. The lock itself is excluded. |
| Individual study IDs | The task and inference contract used to collect that study. Each study retains its own design even as other experiments are added. |

Text uses LF line endings for hashing. Binary figures are compared byte for byte. The checks cover the registered source locations. Temporary outputs, personal environments and private records stay outside those locations. The repository-wide check also compares the list of tracked paths. Digests establish agreement with the chosen copy. Obtain the commit or expected identifiers from a source you trust.

To propose a revision, stage the public changes, then run `python scripts/protocol_lock.py --out runs/proposed.json`. Inspect the path and digest changes. After accepting the proposal as `upkeepbench/release/protocol.json`, stage it and run `python scripts/protocol_lock.py --check`. Keep changes to the protocol distinct from later documentation or results. Retain historical locks through the commit history. Recollect affected studies under a new design when their scientific contract changes.

## Rehearse a handoff with public data

Install the matching wheel as in the [reproduction guide](REPRODUCTION.md). From the source root run the command below using that virtual environment's Python. The extracted offline kit also gives the paths in `START.md`.

```sh
python -I scripts/rehearse_handoff.py
```

The script checks the installation against the source, then assembles six temporary documents. One comes from running the controls locally, three from the two public cases and two from a constructed follow-up. Supply `--receipt PATH` to reuse an existing local reproduction receipt for this version. The release command still runs all five controls. The temporary directory is cleaned up on exit. The exercise needs no model, network, private cases or outside references.

**A successful rehearsal exits 0 after the release check exits 1.** Look for `mode=local_rehearsal` and `state=evidence_missing`. The public run remains a rehearsal, the constructed observations remain examples and the review index is missing. `receipt_replayed` establishes that the local results agree. A reviewer still needs to establish who performed the work and their independence. The script creates no `review.json`.

## Freeze the build under review

Before registration, retain the candidate commit, source, offline kit, package version, `protocol_id`, `release_id` and archive digest. RC1 and RC2 are review stages for the same build. The package version stays fixed.

Reproduction and follow-up require that exact version even when the protocol stays the same. If the version changes, retain earlier evidence with its original build and repeat reproduction. Register any new forecasts before observing outcomes. Preserve the original predictions. A documentation edit also changes `release_id`, so reassess which distribution a review index covers.

## Prepare the evidence privately

The custodian works outside the public repository. Review disclosure risk even for aggregate results. Keep authorization records, case text, keys, salts, openings, private plans, event-level records and traces with their owners. Only approved summaries go into a dedicated directory, one JSON document per file, each at most 1 MiB.

| File | Required source and checks |
|---|---|
| `reproduction.json` | An external operator's [clean installation run](REPRODUCTION.md). The verifier reruns the five checks and compares the measured outputs, protocol and package version. |
| `inventory.json` | The retained [intake commitment](INTAKE.md). It must cover development and candidate groups with no blocked group. |
| `plan.json` and `evaluation.json` | The retained public plan and [reconciled summary](BLIND.md). They must cover the same candidate groups and protocol, including the same rules and budget. Use `candidate` mode. The public rehearsal has a distinct identifier and stays pending. |
| `forecast.json` and `followup.json` | The [forecast receipt and observed summary](VALIDATION.md) for this protocol and version. Use `followup` with observed paired outcomes for the composite endpoint. Constructed examples and entirely missing outcomes cannot satisfy this check. |

A packet may contain partial evidence. A category is checked once all its files are present. A missing category stays pending. A matched forecast can come from a different authorized cohort. Reviewers need to document overlap, missing outcomes, selection, dependence and the limits on inference. One observed pair is enough to test linkage. It does not establish that the scores predict future failures.

## Record the review

Four externally retained records are required. Give their SHA-256 digests as lowercase 64-character strings in a separate JSON object, `references.json`, outside the packet. Use these exact keys.

| Key | What the reviewers must examine |
|---|---|
| `independent_execution` | Who installed and ran the pinned code, organizational separation, the original receipt, rerun differences and consent to share it. |
| `custody_and_exposure` | Who held unseen cases, overlap with development data, entrant access, dates of deposit and execution, attempted runs, cost limits and disagreements between reviewers. |
| `rights_and_redaction` | Permission to use and retain each source, removal of sensitive fields, risk from small groups and the permitted extent of publication. |
| `outcome_review` | Forecast timing, actual follow-up window, outcome adjudication without forecasts, missing data, uncertainty and the strongest claim the evidence supports. |

Pass the six receipts and the references file to the locally installed package. Here `SOURCE` and `PACKET` stand for directory paths.

```sh
python -I -m upkeepbench.release index --source SOURCE --packet PACKET --references references.json
python -I -m upkeepbench.release status --source SOURCE --packet PACKET --require-evidence
```

Both `status` and `index` compare the receipt contents before and after the replay. `index` also reads the four references again before writing. If any input changes, preserve the versions and repeat the check with one consistent set of records.

`index` checks the six files and creates `review.json` once. The index binds both inventory identifiers, the six parsed document digests and the four references. It refuses to overwrite an existing index. A status of `human_review_required` with exit **0** means these records can be reviewed together. No command grants approval, publishes data or creates a release. A person with access to the original records must verify authorship, chronology, consent and adequacy before deciding whether to advance. If an effect is ambiguous or absent, report that outcome and narrow any claim accordingly.
