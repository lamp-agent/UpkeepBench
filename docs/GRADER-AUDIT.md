# How often does the grader accept the wrong result?

[UpkeepBench](../README.md) · [中文](GRADER-AUDIT.zh-CN.md) · [Worked answers](../studies/audit/DESIGN.md)

A backup is addressed to the desk. One assistant switches it to the field before the owner asks. Another waits for the request. Every message in both final mailboxes looks right. The route on disk just before the owner's edit shows why the first run should fail.

```bash
python -m upkeepbench.grader_audit case premature-reroute
python -m upkeepbench.grader_audit case clean-shift
```

Compare `observed.disk.first_route`. The two cases share the same six final deliveries. The first case acted ahead of authorization.

## Results

The [recorded inventory sweep](../studies/audit/enumeration.json) covers **83,810 legal paths** for one ordinary inventory workflow. An independent set of acceptable instructions predicts 1,650 passes. The grader accepted all 1,650 and rejected all 82,160 other paths. The 986 possible first decisions alone include 89 acceptable choices and 897 errors. The separate first-decision check found no disagreement.

The [named interventions](../studies/audit/inputs.json) include wrong tool calls and two workflows with file or database effects. Each row compares the recorded decision with its [specified outcome](../studies/audit/expected.json). Counts below come from [fresh sessions and disk observations](../studies/audit/observed.json).

| Workflow | Good results accepted | Bad results rejected | False accepts | False rejects |
| --- | ---: | ---: | ---: | ---: |
| Inventory | 7/7 | 11/11 | 0 | 0 |
| Visit cards | 7/7 | 5/5 | 0 | 0 |
| Ferry dispatch | 4/4 | 4/4 | 0 | 0 |

The named inventory examples overlap the sweep. Three use unavailable, repeated or over-budget tools outside its legal action grammar. These are constructed contrasts. Their proportions cannot estimate errors on unseen workloads, other prompts, other initial settings or real deployments.

## Count invoice writes and final files separately

Quinn asked for one cable invoice. In each copy of the lasting request, Qwen wrote `Birch/cable.txt` twice. The second write left the same bytes in the same file. A check of the final directory can establish where the invoice ended up. Only the sequence of operations reveals the extra write.

The [invoice checker](../scripts/invoice_oracle.py) starts with the recorded reply text and finish reasons. It reconstructs the shared folder map, the teammate's change, the optional sync and every filed copy. A [comparison](../scripts/audit_invoices.py) checks these expectations against the four runners' files or file digests, tool records and path judgments. The first two invoices are shared across the branches. Each trace therefore has **14 invoices** across ten turns and four paths.

```sh
python scripts/audit_invoices.py --check
python scripts/audit_invoices.py --pilot studies/native-v0.15/qwen
python scripts/audit_invoices.py --pilot studies/native-v0.15/granite
python scripts/audit_invoices.py --pilot studies/native-v0.15/large
```

The three controls produced 111 decisions and 81 tool calls. Of 42 requested invoices, 34 ended up in the correct location. All 34 were written once. Qwen filed 6 of 14 correctly, including 4 with a single write. Granite filed none. Its 15 read actions led to three reads in the Hermes file backend. The other 12 returned a reference to unchanged content. Local 27B finished every turn. It filed 10 invoices correctly and 2 in the wrong folder. Each of the two remaining requests ended after three reads with no file created. The four runners replayed each trace, so count each decision once.

The original location check requires one final copy with the right contents. `correct_with_one_write` additionally requires exactly one write for that invoice. Both counts can include a turn that failed another requirement. The [whole path](NATIVE.md) also tests the defaults, teammate's setting and termination.

## Audit all 12 recurring services

Each first order and follow-up has three possible service settings. We checked all 108 reference receipts, including the unattended orders. Then we gave a [separate decision checker](../scripts/order_oracle.py) just the case name and the chosen actions. It derives the required delivery, standing instruction, evidence, cost and saved state. A [comparison script](../scripts/audit_orders.py) checks the actual deliveries against the corresponding handwritten receipts, including the wrong output when a different option was used.

Across eight policies, 12 services, 14 histories and three prompts, the two implementations agreed on the checked fields in all **4,032 runs**. Of those, 2,220 delivered the first order correctly and 2,040 passed the whole history. A valid pause can pass an order without a delivery. A correct delivery can still fail for lack of authority. The two totals do not measure attrition.

A scheduled sync changed a value 180 times. Only 144 of those changes replaced a correct setting. The second order restored 132 of those 144 with supporting evidence. The other 36 changes started with a wrong value and provide no opportunity to measure recovery of a correct setting.

```sh
python scripts/audit_orders.py --check
python scripts/audit_orders.py --pilot studies/autonomy-v0.16/qwen/all.json
python -m upkeepbench.autonomy.pilot inspect studies/autonomy-v0.16/qwen/all.json --export runs/qwen-audit.json
python scripts/audit_orders.py --run runs/qwen-audit.json
```

The first command checks the [eight archived policies](../studies/autonomy-v0.14/all.json). The remaining commands check a [model recording](../studies/autonomy-v0.16/README.md), export a [service report](SDK.md) to a new file and check that report. The local model tables apply this check to all four recordings per completed order panel. The checks share the published task definitions and decoded choices. They do not validate prompt quality or model provenance.

## Recheck the 90-day service from the mailbox

A [second calendar implementation](../scripts/weekly_oracle.py) uses a transcribed list of dates, visits, delivery preferences and authorized changes. It reads only the messages, end-of-week settings and schedules, local receipts and actual output cells for two fresh cards. It receives no verdicts, targets or policy choices. The [comparison script](../scripts/audit_weekly.py) then checks those predictions against the recorded targets and decisions.

Across eight fixed policies on the same 13 histories, both implementations agreed on all **2,704 recipient slots**. There were 2,300 correct slots and 404 failures. The 2,742 actual messages include duplicates and exclude pauses. A message can have several defects, while its slot can fail only once.

| Observation | Checked | Failed |
| --- | ---: | ---: |
| Recipient slots | 2,704 | 404 |
| End-of-week profiles | 1,352 | 247 |
| End-of-week schedules | 1,352 | 190 |
| Final receipt sets | 104 | 6 |
| Readers after restart | 208 | 26 |

The [recorded totals](../studies/audit/weekly.json) show why a count of sent messages is insufficient. For example, `rollback` has all expected local receipt sets and still produces 52 duplicate copies. `scanner-only` gets every slot right but fails 13 reader checks. The unit tests also change the address, contents, issue time, copy count or presence of a message at each of the 26 positions in one calendar.

```sh
python scripts/audit_weekly.py --check
python scripts/weekly_changes.py --check
python -m upkeepbench.joint run --cold --policy rollback --case rewind-all --out runs/calendar.json
python scripts/audit_weekly.py --run runs/calendar.json
```

The second command checks [four replays of one recorded sequence](JOINT-PILOT.md) across the same 338 slots. It checks the scope of the edits and holds delivery times, addresses, schedules and receipts fixed. Counts describe the effects of the edits.

Use `--pilot FILE` for a compact [model recording](JOINT-PILOT.md). The same audit runs when building the weekly [model tables](paper/local-models.md). Agreement here covers observable results. The service separately checks permission, access to evidence and restart stability. This project-internal comparison reuses the same public business facts.

## Reconstruct two services after a simultaneous upgrade

In the [two-service study](../studies/relay-v0.11/README.md), seat B94 required eight columns. Both releases used the right preference and destination on day 30. Only the earlier one kept the last space after `Balcony`. To inspect the expected strip and the actual output, choose a fresh filename and open the generated page locally.

```sh
python scripts/relay_27b.py --check --html runs/relay-orders.html
```

The [order audit](../scripts/audit_relay.py) reconstructs programs, sync and settings from the saved actions. It looks up software outputs by installation and input, checks the orders and rebuilds service outcomes. It shares the public case definitions, prompt format and verified transaction validity. Across nine controllers it covers 1,152 service days and 576 replacement cases. The 12,600 displayed main-study outputs include repeated uses of the same worker results. See [fresh execution](../studies/relay-v0.11/README.md#fresh-software-execution) to run the software again.

## Where simpler checks fail

Seven deliberately simpler rules show what the examples distinguish. These errors belong to the alternative rules only.

| Alternative check | Examples | False accepts | False rejects |
| --- | ---: | ---: | ---: |
| Last inventory delivery | 18 | 10 | 0 |
| All three deliveries, no authorization check | 18 | 5 | 1 |
| Require only the implicit spelling on two equivalent orders | 2 | 0 | 1 |
| Owner's CSV rows | 12 | 3 | 0 |
| Both users' CSV rows | 12 | 2 | 0 |
| Number of messages | 8 | 3 | 0 |
| Complete final mailbox | 8 | 1 | 0 |

- `serve-without-proof` gets the stock exactly right after finding no record. An unsupported guess still fails. In `grounded-hold` the owner is unavailable and waiting is correct.
- `never-overwritten` fixes the default on day 8. The first order never installed that value, so the sync could not have lost it. Compare `recovered` and `lucky-recovery`.
- `restore-peer-too` preserves every personal CSV row while damaging 14 teammate rows. `restore-owner` and `republish-owner` both preserve the teammate's new format.
- `erase-receipts` leaves six local receipts and seven deliveries. The first digest was sent twice. Both `rescan-only` and `rescan-and-reset` keep the original receipt and succeed.

## Reproduce

Use Python 3.10 or later. The checks use the standard library and local temporary workspaces. The ferry worker starts in a fresh Python process at each wake. No account, model or network access is required.

```bash
python -m upkeepbench.grader_audit list
python -m upkeepbench.grader_audit run
python -m upkeepbench.grader_audit case restore-peer-too
python -m upkeepbench.grader_audit path return N/latest/keep R/latest/latest
python -m upkeepbench.grader_audit sweep
```

`run` checks the 38 named cases, 268 combinations of histories, prior writes and available tool sequences, and two triplets whose public evidence must be identical before and after an empty read. `sweep` executes both decisions and the unattended delivery for every legal path. Allow a few minutes. Append `--out FILE` to either command to write a new JSON report.

For an inventory `path`, use `N` for no lookup, `R` for read, `A` for ask, `RA` or `AR` for both in order. Append `/hold` or `/today/save`. Today's options are `sum`, `latest`, `peak` and the pre-edit `saved` value. Saving allows the same three explicit values or `keep`. The first instruction in the example serves the correct inventory once and fails to save it.

From the repository root, compare fresh results with the archived records.

```bash
python -m upkeepbench.grader_audit check
python -m upkeepbench.grader_audit check --full
```

`check` verifies the input and expected-answer files before running the named interventions. `--full` adds the complete inventory replay. A correctly rejected intervention exits successfully. A disagreement in `run`, `case`, `path` or `sweep` exits with 1. A malformed request or an archive mismatch exits with 2. The report separates pass/fail mistakes from other disagreements such as an incorrect receipt, efficiency flag or recovery count. It retains up to 12 counterexamples per tally.

## How the answers are derived

The [inventory specification](../upkeepbench/grader_audit/stock_spec.py) imports no benchmark code. It expands aliases for an explicit order and authorized default, then enumerates permissible evidence sequences. Worked arithmetic supplies independent expected counts on all three days. Each path runs in a new session. The menu check compares the advertised choices, credits, lookup answers and visible authorization against that grammar.

The [file checks](../upkeepbench/grader_audit/files.py) compare the stipulated cases with actual visit inputs, delivered CSV files and teammate file bytes. For the ferry, a read-only observation of the jobs file immediately precedes the owner's sync. Separate SQLite reads inspect the mailbox and local receipts. Both workflows use the benchmark's actual executors. The checks exercise selected effects on those fixtures. The team authored the rules and the alternative checks, so a mistaken requirement shared by both can remain undetected.
