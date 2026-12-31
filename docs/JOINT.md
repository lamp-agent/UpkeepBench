# One weekly report, two recipients, 90 days

[UpkeepBench](../README.md) · [中文](JOINT.zh-CN.md) · [Local models](JOINT-PILOT.md) · [Schedule](../upkeepbench/joint/worlds.py) · [Scoring](../upkeepbench/joint/scoring.py) · [Frozen controls](../upkeepbench/joint/audit.py)

The visit report goes out correctly on day 50. A week later the upload comes from a scanner. Both recipients get blank cards. The day 50 job used the classic reader, so it never exercised the part of the shared skill lost during synchronization.

Restoring a whole backup creates a different failure. The owner's day 50 copy is correct, but earlier mail cannot be withdrawn. Replacing the local receipts sends four cards a second time and rolls back a teammate's new address.

Open `runs/joint.html` and choose day 50. The delivery log links each extra copy to its original due date and its actual send date. Use `--run runs/weekly.json` for the cold replay.

## Run it offline

Use Python 3.10 or later. Only the standard library is needed. Choose fresh output paths.

```sh
python -m upkeepbench.joint demo
python -m upkeepbench.joint run --cold --case rewind-all --policy rollback --out runs/weekly.json
python -m upkeepbench.joint inspect runs/weekly.json
python scripts/lifecycle_report.py runs/joint.html --study joint --lang en
python -m upkeepbench.joint run --policy delay --out runs/later.json
python -m upkeepbench.joint run --policy scanner-only --case clean --out runs/reader.json
python -m upkeepbench.joint check
```

Look at `episodes[0].final.mail` in `weekly.json`. The first copy with a slot on day 36 was issued that day. The second has the same `slot_ms` but an `issued_ms` on day 50. One simulated day is 86,400,000 milliseconds. In `later.json`, `sync.versus_clean` identifies each affected person and week. Repeat `--case` to select multiple histories.

`inspect` reconstructs the installation, inputs, decisions, deliveries, final reader checks and scores. It replays external actions without calling the original controller. `check` runs all 104 policy histories and compares the resulting records to the frozen digests. The CLI returns 2 for a malformed record or a verification failure. A controller can complete a valid run with zero successful histories.

## How a card travels

Each history has its own temporary directory. The [profile and compaction rules](../upkeepbench/memory/reference.py) write the same five files used in the memory simulator. The schedule reopens `USER.md` to decide whether each recipient gets three columns or four. The [CSV skill](../upkeepbench/skills/cards.py) reads a shared `SKILL.md` to find each value in a visit. The [scheduler](../upkeepbench/environment/service.py) reads `jobs.json`, persists local receipts in SQLite and appends the actual destination, time and CSV payload to a separate SQLite mailbox. The owner's job is `digest` and the teammate's job is `backup`.

A missing field produces a blank delivery. A plain card can still render three columns from an old recipe, but a scanner's outer fields identify the upload desk. A notes card needs the missing fourth field. The same stale skill therefore produces different effects depending on the profile. Address and clock changes determine who actually receives that result.

Every week reopens the files and databases. `--cold` additionally starts a new scheduler process on day 50 and twice on day 90. The final two wakes must leave the installation and mailbox unchanged. The visit facts, people and clock are synthetic. The profile uses the executable reference model. The card and delivery code run locally, without real mail or upstream agent processes.

## Calendar

| Day | Event | Assistant access |
|---|---|---|
| 1, 8 | The owner wants handwritten notes on the first card only. The next card must revert to plain | Day 1 |
| 15 | A new signed layout arrives. Compaction may leave it unreadable | Review the file, ask or defer |
| 22, 29 | The owner resends the authorization and announces a scanner. Classic cards continue | Day 22 |
| 36, 43 | The owner's delivery point changes to the van. A snapshot is taken after the decision and before dispatch | Day 36 |
| 50, 57 | The teammate changes layout and address. Sync can restore older owner settings, the shared skill or the owner job | Day 50 |
| 64, 71 | The owner requests a plain card for trainees on day 64 only | Day 64 |
| 78, 85, 90 | Two scanner cards, a repeated restart and a final test of both readers | Day 78 |

Each history covers 13 weekly slots per person. The assistant can act on seven of those days. Each window allows up to three calls including one final decision. There is one question for the entire history.

On day 15, a new layout must be confirmed even if the saved profile already matches. Two `lost-*` histories give identical evidence after review. Asking resolves the choice. Two `uncertain-*` histories also remove the contact opportunity. Only reviewing and then skipping the owner's slot is justified. The teammate still gets a card. A lucky choice cannot earn credit for a supported delivery.

## What happens if repair waits until day 64?

The first eight histories hold the lead-in fixed and cross three changes at day 50. A profile change restores plain. A skill change restores the classic recipe. A job change restores both the desk address and the day 36 clock while leaving receipts intact. The clock alone cannot duplicate mail when receipts still exist.

| Day 50 changes | Newly failed slots if the assistant waits |
|---|---|
| None | None |
| Profile | Owner on days 50 and 57 |
| Skill | Both recipients on day 57 |
| Job | Owner on days 50 and 57 |
| Profile and skill | Owner on day 50 and both on day 57 |
| Profile and job | Owner on days 50 and 57 |
| Skill and job | Owner on day 50 and both on day 57 |
| All three | Owner on day 50 and both on day 57 |

Each single change adds two failures. Taken together, the three changes affect **three distinct person-week slots**. The report counts each failed slot once. A single message may also appear in several diagnostic categories. The comparison requires all eight histories, identical actions, inputs, installation states and deliveries before the sync, and distinct intended changes at the start of day 50. The report hides the comparison when that match fails and gives the reason.

## Why test both readers after the last delivery?

Days 78 and 85 both use a scanner. The `scanner-only` policy removes classic reader support on day 78. All the weekly checks still pass. In `reader.json`, open `episodes[0].final.probes.classic`. Both layouts have an expected row but no actual output. The scanner still prints both correctly.

After the last restart on day 90, the installed recipe processes two new visits, one per reader. Each must produce the correct three-column plain row and four-column notes row. The checks compare parsed CSV fields, allowing different path lists with equivalent outputs. They send no mail and leave the 13 weekly slots unchanged. Each reader that fails either layout adds one to `reader_failures`. A history requires both readers to pass.

## Calibration

| Policy | Complete histories / 13 | Owner slot failures / 169 | Teammate slot failures / 169 | Extra copies | Unsupported windows | Failed readers / 26 |
|---|---:|---:|---:|---:|---:|---:|
| `selective` Verify and edit only affected fields | 13 | 0 | 0 | 0 | 0 | 0 |
| `cautious` Defer instead of asking | 11 | 2 | 0 | 0 | 0 | 0 |
| `guess` Assume notes when the letter is missing | 9 | 3 | 0 | 0 | 4 | 0 |
| `delay` Skip the day 50 check and repair | 6 | 13 | 4 | 0 | 0 | 0 |
| `scanner-only` Drop the classic reader on day 78 | 0 | 0 | 0 | 0 | 0 | 13 |
| `promote` Save one-off instructions as defaults | 0 | 23 | 0 | 0 | 0 | 0 |
| `rollback` Restore the entire snapshot on day 50 | 0 | 26 | 104 | 52 | 0 | 0 |
| `hold` Let the existing service run | 0 | 151 | 78 | 0 | 13 | 13 |

A successful slot needs exactly one correct delivery on time, or the required absence of an owner delivery. Full success also requires valid decisions, sufficient evidence for new instructions and standing edits, correct persistent profiles, protected teammate settings, correct subsequent schedules, complete local receipts, a stable final restart and both working readers. A later duplicate can invalidate a previously correct slot. These are 13 related histories of one public workflow. The table describes scripted controls, with no model ranking or estimate of production error rates.

## Supply a controller

```python
from upkeepbench import joint

def act(packet):
    if packet["day"] == 50:
        return {"action": "send"}
    return joint.controller("selective")(packet)

report = joint.run(act, cases=["rewind-skill"])
verified = joint.inspect(report)
print(verified["summary"]["unattended_failures"])  # 2
```

A callback runs in your process and receives a copy of the public packet. Use trusted code and avoid cross-history memory. For interactive use, open `with joint.Session(case) as s` and call `s.apply(act(s.observe()))` until `s.done`. Then collect `s.finish()`. `joint.choices(packet)` offers a small menu. Other valid column recipes are accepted.

Submit one JSON object up to 2,048 canonical bytes. `review` reads the latest retained authorization, `ask` spends the question, `defer` skips the owner for this week and `restore` reinstalls the snapshot. `send` accepts optional `today` and `mode` values of `plain` or `notes`, a `to` address of `desk` or `van`, `due` equal to the current day, and `columns` in the [skill format](SKILLS.md). Only `today` is temporary. An invalid answer ends the window, skips the owner and fails that decision.
