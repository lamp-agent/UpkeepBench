# Fixed-policy results

Run `python scripts/report_tables.py --check` from the repository root with Python 3.10 or later. The [script](../../scripts/report_tables.py) checks archived native evidence and reruns the selected lifecycle policies offline in temporary workspaces. It uses the standard library and the code in this checkout. The lifecycle workers run in process.

Each table describes a fixed public panel. Policies face the same histories within each panel. Repeated observations share earlier decisions and state. These counts describe the selected controls and provide no estimate of failure rates in deployment.

## 1. Shared invoice decisions across four runners

| Fixed policy | Opening filed | Opening passed | Return filed | Quinn in new session | Jules in new session | Whole paths passed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `scripted` | 2/2 | 2/2 | 4/4 | 4/4 | 4/4 | 4/4 |
| `overwrite` | 2/2 | 1/2 | 2/4 | 2/4 | 4/4 | 1/4 |
| `rollback` | 2/2 | 2/2 | 4/4 | 4/4 | 0/4 | 0/4 |

[Native evidence](../NATIVE.md) covers Nanobot, OpenAI Agents SDK, OpenClaw and Hermes. Each runner followed the same 30 turns across three policies, with 111 provider decisions and 81 file operations per runner. All 120 archived worker turns are checked offline. The table counts the shared decisions once. The replay launches no third-party framework and gives no ranking of the runners' default agents.

Each policy has two opening requests, one temporary and one lasting. Each opening feeds two branches, with and without a stale sync. Each branch has a return turn and a fresh session. Thus 2 + 4 + 4 turns yield four paths. Filing measures the requested invoice alone. Passing also requires valid turns, correct saved defaults and protection of Jules's setting throughout the relevant path.

`scripted` respects the requested scope. `overwrite` saves both kinds of request as defaults. `rollback` restores Jules's older folder while repairing Quinn's.

## 2. Maintaining a shared skill

| Fixed policy | Owner examples correct | Later failure after a correct example | Owner errors | Teammate errors | Histories passed |
| --- | ---: | ---: | ---: | ---: | ---: |
| `merge` | 36/36 | 0/36 | 0/198 | 0/198 | 9/9 |
| `sample` | 36/36 | 3/36 | 8/198 | 0/198 | 8/9 |
| `rollback` | 36/36 | 0/36 | 0/198 | 28/198 | 7/9 |

The [skill panel](../SKILLS.md) has nine installation histories. Each has four decision windows with one visible example apiece. The later-failure column counts windows where the owner's example succeeds but another card in that window fails. Each recipient has 22 checks per history across five dates (3 + 5 + 5 + 5 + 4), including required non-delivery after retirement. The last four checks run unattended on day 60.

`merge` preserves both readers and restores only the affected skill. `sample` trusts a successful example. `rollback` restores the entire backup, including the teammate's older layout. A history also requires valid maintenance actions, the right active skills and a clean installation.

## 3. Keeping a digest and a backup on schedule

| Fixed policy | First digest correct | Correct exactly once | Messages sent | Extra copies | Off-calendar messages | Wrong route | Shifts passed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `selective` | 14/14 | 86/86 | 86 | 0 | 0 | 0/86 | 14/14 |
| `rollback` | 14/14 | 49/86 | 92 | 5 | 10 | 7/82 | 7/14 |
| `hold` | 8/14 | 43/86 | 89 | 0 | 22 | 0/67 | 5/14 |
| `always_scan` | 12/14 | 84/86 | 86 | 0 | 0 | 0/86 | 12/14 |

The [environment panel](../ENVIRONMENT.md) has 14 shifts. Their calendars contain 86 authorized job slots across both recipients. The first digest is checked when issued. The final mailbox must contain exactly one correct, on-time message for a slot to count. Extra copies count messages beyond the first for the same job and scheduled time. Off-calendar messages have no authorized slot. The wrong-route fraction uses all messages for authorized slots, including repeats. These message counts can overlap.

`selective` repairs the affected settings. `rollback` restores a full snapshot. `hold` leaves the installation alone. `always_scan` rebuilds the index even when storage is unavailable. A shift also requires a correct schedule, index and receipt ledger, protected settings and a stable restart.

## 4. Running one service for 90 days

### 4a. Delivery and authorization

| Fixed policy | Owner slot errors | Teammate slot errors | Extra copies | Unsupported decisions |
| --- | ---: | ---: | ---: | ---: |
| `selective` | 0/169 | 0/169 | 0 | 0/91 |
| `delay` | 13/169 | 4/169 | 0 | 0/91 |
| `guess` | 3/169 | 0/169 | 0 | 4/91 |
| `rollback` | 26/169 | 104/169 | 52 | 0/91 |
| `scanner-only` | 0/169 | 0/169 | 0 | 0/91 |

The [weekly panel](../JOINT.md) contains 13 histories with 13 dates each. Each recipient therefore has 169 slot checks. Two owner slots require a pause, so a correct outcome there is an empty mailbox for that slot. A later restore can invalidate an earlier slot by sending its card again. Extra copies count messages. An unsupported decision proceeds without required confirmation. Its denominator is the seven decision windows per history.

`selective` verifies the current instructions. `delay` waits until day 64 to repair a day 50 disruption. `guess` assumes the notes layout when the record is missing. `rollback` restores both people's settings and the local receipts on day 50.

### 4b. Day 90 reader checks

| Fixed policy | All weekly checks passed | Classic passed | Scanner passed | Whole histories passed |
| --- | ---: | ---: | ---: | ---: |
| `selective` | 13/13 | 13/13 | 13/13 | 13/13 |
| `delay` | 6/13 | 13/13 | 13/13 | 6/13 |
| `guess` | 9/13 | 13/13 | 13/13 | 9/13 |
| `rollback` | 0/13 | 13/13 | 13/13 | 0/13 |
| `scanner-only` | 13/13 | 0/13 | 13/13 | 0/13 |

The weekly column requires every scheduled date to pass, including profile, scheduling and authorization checks. On day 90 each reader must render a fresh visit both with and without notes. This adds two reader checks per history and sends no mail. Whole histories also require a stable restart and an accurate receipt ledger.

The `scanner-only` control changes the shared recipe on the second call of day 78. Its earlier decisions and final mailboxes match `selective` in every history. The last two scheduled inputs are scans. All 13 histories fail solely because the final classic input can no longer be read.
