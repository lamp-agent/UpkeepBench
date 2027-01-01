# Submit cases and check which ones must stay together

[UpkeepBench](../README.md) · [中文](INTAKE.zh-CN.md) · [Example manifest](../examples/contributions/manifest.json) · [Contribution guide](../CONTRIBUTING.md)

A public invoice task and a new reminder task might share a change to the same history store. A different task name does little to separate them. A third case can connect two otherwise unrelated projects through the same workflow. The intake tool follows these links across the full inventory before assigning any case.

This tool checks local declarations, material bytes and group assignments. A **candidate** is a proposed holdout that cleared those checks. Independent custody, authorization, exposure history and a later external run all require evidence outside this inventory.

## Try the public example

Use Python 3.10 or later at the repository root. No network connection, model or additional package is needed. Use fresh output names each time.

```sh
python -m upkeepbench.intake check examples/contributions/manifest.json --materials examples/contributions/materials --local-plan runs/intake/plan.json
python -m upkeepbench.intake commit examples/contributions/manifest.json --materials examples/contributions/materials --out runs/intake/public.json --opening runs/intake/opening.json
python -m upkeepbench.intake verify examples/contributions/manifest.json --materials examples/contributions/materials --receipt runs/intake/public.json --opening runs/intake/opening.json
```

The two material files contain the public synthetic [clarification cases](../upkeepbench/memory/clarify/cases.json) at revision `e2efbb9c15a0`, one service per file. They share a project, change, author and source. Both have already been used for development. Expect **two development cases, one group, zero candidates** and zero review records. The example makes no external approval claim. Adding `--require-candidates` to any of these commands will reject this development-only inventory.

`check` prints an aggregate data summary covering origins, permission scopes, redaction status, prior exposure, review counts and reasons for blocked groups. `--local-plan` also writes group membership and reasons to a restricted file. `commit` creates two files. It does not use Git or publish anything.

| File | Keeper and purpose |
|---|---|
| Manifest, materials and optional local plan | Custodian. Store in a restricted location outside the public checkout. Keep source agreements, reviewer decisions and the identity mapping there too. |
| `--opening` | Custodian and authorized independent executor. Keep this random value separate from the public receipt. |
| `--out` from `commit` | Public receipt. Contains only a schema name, case and group counts per split, and one digest. Check whether the aggregate counts are suitable for release. |

## Prepare an inventory

A text editor and the commands above are enough. Copy the [example](../examples/contributions/manifest.json) to the custodian's workspace. Include the prior development inventory alongside proposed candidates. Record known historical aliases and relationships before inspecting results. Keep actual names, contact details, source paths and request text out of the manifest.

Use schema `upkeepbench.intake/1` with a nonempty `cases` array. Labels are 1–64 lowercase ASCII letters, digits, periods or hyphens and start with a letter or digit. A label points to the same party or record throughout the inventory. Keep a stable mapping for renamed projects and contributor teams.

| Case field | What to record |
|---|---|
| `id`, `material_sha256` | Unique case label and lowercase SHA-256 of the exact approved bytes. Use `python -m upkeepbench.intake fingerprint examples/contributions/materials/invoices.json` to see the format. |
| `origin`, `source`, `revision` | `synthetic`, `adapted` or `contributed`, the source family and its revision. Use the same source label across revisions. |
| `project`, `workflow`, `change` | Upstream project, recurring operation and change family. Reuse a label for related variants. |
| `owner`, `author_team` | Source owner and the team preparing the task. Use one namespace for organizations in all roles. |
| `permission` | `scope` is `redistribute` or `evaluation`. `record` identifies the permission evidence kept by the custodian. Public material requires `redistribute`. |
| `redaction` | `status` is `reviewed` with a `record` of the check. Only synthetic cases may use `synthetic` with a record of how they were created. |
| `intent`, `public`, `debugged` | Declare `development` or `candidate`. Both exposure fields describe the entire history. Omission or `null` means unknown. A prior pilot or tuning run counts as debugging. |
| `reviews` | Array of approval records for this material version. An omitted array counts as zero approvals. |

The material directory must contain exactly one regular file named `<id>.json` per case. The tool hashes bytes without running or interpreting the contents. A change to whitespace or line endings requires a new digest. Review content and expected behavior separately. Keep other files outside that directory.

For each approval supply `reviewer`, `team`, a unique `record`, `decision` set to `accept` and the approved `material_sha256`. A reviewer may review several cases with separate records and the same affiliation. A second approval must come from a different person and a different team. Preserve unresolved objections and earlier versions in the review history. A rejected or stale decision in the submitted version stops intake.

The optional top-level `links` array contains pairs of case IDs such as `[["invoices", "reminders"]]`. Include shared templates or common upstream changes that the ordinary fields miss. Unknown endpoints, repeated links and self-links are rejected.

## How candidate screening works

For a candidate inventory add a top-level `custody` object. Its `entrants` field lists the participating teams. `custodian` and `executor` identify different teams responsible for storage and the independent run. `mandate` and `development_inventory` identify their appointment record and the prior development register checked by the custodian. Retain those documents separately.

1. Match cases by project, workflow, change, source, material digest and contributing parties. The owner of one case can be the author of another. Add the explicit links and follow every chain. Sorting IDs, reviews, links and entrant lists makes the partition insensitive to file ordering.
2. Keep all-development groups together. A candidate connected to development, prior publication, prior debugging or unknown exposure blocks its entire group. Missing custody or an absent development inventory also blocks proposed candidates.
3. Candidates need two review teams outside the contributor, participant and custody roles. Candidate authors and owners must be separate from participating teams. Neither the custodian nor the executor may be an entrant or contributor.
4. Any blocked group stops the commitment. Check the local plan and the evidence behind the labels. Keep exposed work in development. When checking an actual candidate panel use `--require-candidates` throughout.

Exit code `0` means the requested local check completed. Code `1` indicates a blocked group, no required candidate or a receipt mismatch. Code `2` indicates invalid input, insufficient permission records, stale materials or a file error.

## Check authorized candidates privately

Install the agreed wheel using the [reproduction guide](REPRODUCTION.md). In a restricted location outside the public checkout, the custodian prepares `manifest.json`, `materials/` and two empty directories, `local/` and `retained/`. Use the virtual environment's Python. Inspect `local/groups.json` and resolve blocked groups before the second command.

```sh
python -I -m upkeepbench.intake check manifest.json --materials materials --require-candidates --local-plan local/groups.json
python -I -m upkeepbench.intake commit manifest.json --materials materials --require-candidates --out retained/intake.json --opening local/opening.json
python -I -m upkeepbench.intake verify manifest.json --materials materials --require-candidates --receipt retained/intake.json --opening local/opening.json
```

The [evaluation plan](BLIND.md) uses these file names. Only the approved `retained/intake.json` is copied to the review packet as `inventory.json`.

## Independent verification

Before a run, the custodian checks the underlying documents and inventory coverage, then keeps the opening offline and deposits the public receipt with an independent party. The executor obtains that original receipt separately. Run `verify` before and after evaluation against the same frozen inputs. It checks the material files again, recomputes the split and compares the whole receipt. It sorts unordered lists and fills the documented defaults in the manifest. Material bytes must match exactly. A fresh commitment uses a new 32-byte random opening and produces a different digest.

Matching receipts establish consistency with the retained inventory. They cannot detect omitted historical cases, aliases concealed by contributors, false declarations, or a coordinated replacement of both the receipt and the inputs. Record a separate execution report with the frozen protocol, controller version, budget, coverage, failures and independently recomputed outcomes. Never publish case-level records or openings for active holdouts.
