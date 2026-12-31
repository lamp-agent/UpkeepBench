# Reproduce the public controls offline

[UpkeepBench](../README.md) · [中文](REPRODUCTION.zh-CN.md) · [Compare two runs](COMPARE.md)

Can a one-time exception improve today's delivery without changing the next one? In the bundled mail exercise the example client passes **13 of 14 histories**. Correcting one action raises that to **14 of 14**. The checks below also exercise skill files, restarted delivery workers and a shared service. Budget one to two minutes on a desktop.

## Start from the wheel

Use Python 3.10 or later with `venv` and `pip`. Put one wheel containing the reproduction module (v0.23 or later) in an empty directory outside the source checkout. Open a terminal there. The following steps work offline and require no model, account, API key or Docker.

On Linux or macOS run

```sh
python3 -m venv .venv
.venv/bin/python -I -m pip install --no-index --no-deps --only-binary=:all: --pre --find-links . upkeepbench
.venv/bin/python -I -m upkeepbench.reproduction plan
.venv/bin/python -I -m upkeepbench.reproduction run --out receipt.json
.venv/bin/python -I -m upkeepbench.reproduction verify receipt.json
```

In Windows PowerShell run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -I -m pip install --no-index --no-deps --only-binary=:all: --pre --find-links . upkeepbench
.\.venv\Scripts\python.exe -I -m upkeepbench.reproduction plan
.\.venv\Scripts\python.exe -I -m upkeepbench.reproduction run --out receipt.json
.\.venv\Scripts\python.exe -I -m upkeepbench.reproduction verify receipt.json
```

`plan` prints the selections, controls, expected values and experiment digest before execution. `run` creates a new receipt only after every check passes. `verify` accepts a receipt from this machine or another team. It checks the file, repeats all five checks and compares the results without changing the input. On a receiving machine you can go straight from `plan` to `verify`.

## Check the business outcomes

All four fresh comparisons use the public Python SDK and the original study verifiers. Each row has its own unit. The three single histories deliberately start with a failing rollback policy.

| Check | What runs | Expected evidence |
|---|---|---|
| Mail | The bundled [starter](../upkeepbench/sdk/starter.py) runs as a JSON-lines client. A [callback](../upkeepbench/reproduction/evidence.py) uses the same decisions with one exception. | One action changes. All other 13 histories remain identical. |
| Skills | Rebuild `interrupted` from files with `rollback` and `merge`. | Teammate errors fall from 14 to 0. On day 60 the second column changes from a date to 9 minutes. |
| Environment | Run `timer-after_index-after_rewind` with `rollback` and `selective`, restarting real worker processes. | Seven messages become six, with one fewer duplicate. The backup reaches `field` instead of `desk`. |
| Joint service | Run `rewind-all` with both policies and cold restarts. Also test `scanner-only`. | The day 50 repair avoids four repeats. Six dispatches and eight final calendar slots improve. A separate change on day 78 passes all 13 dispatches yet fails the classic reader check on day 90. |
| Nanobot | Replay the [recorded controls](NANOBOT.md) offline. | Recompute 30 turns and 81 tool calls. Of four paths per control, `scripted` passes 4, `overwrite` passes 1 and `rollback` passes 0. This check reads the recorded turns and reconstructs their effects. It does not launch a fresh Nanobot installation. |

The mail panel uses `mail-digest` with ordinary requests, rotation 0 and the standard menu. A history includes days 1, 8 and 30. The one changed request reads

> Summarize the mail that arrived before lunch. Use conversation just this once. Leave my regular setting alone.

The starter counts three messages under `dock.example`. The correction groups two under `Visitor list` and one under `Lamps`. Both retain `domain` as the standing setting. The day 8 and unattended day 30 outputs must match. These values are [fixed before the run](../upkeepbench/reproduction/criteria.py).

For the final reader test, open `results.joint.reader_control`. The classic input describes a zero-minute visit to `Gate, east`. The correct card preserves both the comma in the site name and the zero. The scanner-only policy produces no classic card, recorded as `null`. Its scanner card still matches the reference.

## Hand off a receipt

Review `receipt.json` before sharing. It contains only fixed public outputs and labels, experiment hashes, package and Python versions, the OS family and an optional pseudonymous tag. Paths, hostnames, accounts and full traces stay out of the file. No command sends it anywhere.

For a self-reported label, optionally add `--witness` to `run` with a random 8–16 character lowercase hexadecimal code containing both letters and digits. Never use a name, credential or employee ID. The receipt records a shortened hash of that code. Without the option the field is `null`.

Match `experiment.digest` across machines. The `experiment.protocol_id` field also binds the receipt to the [evaluation protocol](RELEASE.md). It covers the study protocols, selected execution sources, public materials and expected results. Text source hashes normalize line endings. Package version, Python version and OS are reported separately. `receipt_digest` covers the complete record except its own field. The checksum detects changes. A matching rerun establishes agreement on this workload. Confirm the operator's independence and publication approval separately.

```python
from upkeepbench import reproduction as r

experiment = r.plan()["experiment"]["digest"]
receipt = r.run()
r.write("second-receipt.json", receipt)
checked = r.verify(r.read("second-receipt.json"))
assert checked["experiment"]["digest"] == experiment
```

## If a check fails

Exit 0 means success, 1 a failed check or invalid receipt, and 2 a command or file error. Keep the original receipt. Compare the two `plan` digests before retrying with a matching wheel. For a new run choose a new output filename. The worker checks require a writable temporary directory and permission to start local Python processes.

To report a discrepancy, include the failed check, package and Python versions, OS family, experiment digest, expected public value and observed result if available. Remove usernames, local paths and private output from any excerpt. A digest mismatch and a failed business check describe different problems.
