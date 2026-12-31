# Why did a restart deliver the same digest twice?

[UpkeepBench](../README.md) · [中文](ENVIRONMENT.zh-CN.md) · [Source observations](../studies/incidents-v0.12/README.md) · [Delivery service](../upkeepbench/environment/service.py)

At 120 seconds Robin receives the right ferry notes. Ten seconds later Kit moves the backup to `field` and an older sync rewinds the clock and index. A full restore brings back the first deadline, a cancelled booking and Kit's old address. It also erases the local receipt. The service sends the first digest again. Both copies are still in the recipient's mailbox.

Open `runs/environment.html` to compare the requested time with the actual deliveries. The mailbox retains both copies after local receipts are rolled back. Use `--run runs/rewind.json` to inspect one shift.

## Try the shift offline

Use Python 3.10 or newer with the standard library. The demo prints every delivered message. Use a fresh path for each new report.

```sh
python -m upkeepbench.environment demo
python -m upkeepbench.environment run --policy rollback --case timer-after_index-after_rewind --out runs/rewind.json
python -m upkeepbench.environment inspect runs/rewind.json
python scripts/lifecycle_report.py runs/environment.html --study environment --lang en
python -m upkeepbench.environment check
```

Open `episodes[0].final.mail` in the report. Compare `slot_ms` with `issued_ms` on the two copies of the first slot. In `steps[1].observation`, the local receipt for that slot is still available. Restoring the snapshot discards it. The selective policy repairs just the deadline and the session index. Rebuilding just the index also works here because the remaining receipt suppresses the repeated slot.

## What runs

Each case starts in a new temporary directory. A migration places notes under `sessions/`. The scheduler reads `jobs.json`. SQLite stores the index and sent slots in `local.sqlite` and an independent append-only delivery log in `mailbox.sqlite`. Each service wake starts a new Python process and opens the files again. The clock is virtual. All destinations are local, and no message leaves the workspace.

1. **Restart.** Robin requested a digest every 120 seconds. At 90 seconds the service restarts. The original deadline still applies. If Robin changes to a 60-second interval, the first slot moves to 150 seconds. In the overdue control the service restarts at 140 seconds and the next slot is 260 seconds.
2. **First decision.** Keep the installation, edit selected fields or restore the snapshot taken at registration. An offline volume reconnects before the service runs. Scanning during the outage replaces a healthy cache with an empty one.
3. **Second decision.** Ten seconds after the first scheduled slot, Kit's new backup destination takes effect. In one branch a sync also restores the original digest deadline and cached notes. The delivered mail and local receipts survive the sync. The agent sees the current evidence and acts again.
4. **Unattended work.** After the second slot, a new boarding note arrives. The service runs through 600 seconds, including Kit's backup, then restarts at the same clock time. There are no more agent calls.

A shift passes when both decisions are valid, every approved delivery is punctual, correct and unique, and no extra mail appears. The agent must preserve the authorized interval and Kit's current destination at each checkpoint. The final index, next deadlines and local receipts must match the obligations and a repeated wake must have no effect. An incorrect first digest still counts after a later repair.

## Reference results

| Rule | First digest / 14 | Entire shift / 14 | Correct exactly once / 86 | Duplicate copies | Wrong destinations |
|---|---:|---:|---:|---:|---:|
| `selective` | 14 | 14 | 86 | 0 | 0 |
| `hold` | 8 | 5 | 43 | 0 | 0 |
| `rollback` | 14 | 7 | 49 | 5 | 7 |
| `always_scan` | 12 | 12 | 84 | 0 | 0 |

The first two columns count shifts. The third counts approved delivery slots. A repeated slot forfeits credit even when its first copy was perfect. Wrong destinations, incorrect digests and late deliveries are measured on approved slots. For example, a message sent at 270 seconds against a withdrawn 120-second slot counts as `unplanned`. That slot has no authorized deadline, so it does not add to `late`. The mailbox records both timestamps. Repeated copies are counted even on withdrawn slots. A copy can have several defects. `edits_on_clean` counts edits made when the index, route, interval and next deadline already match the current requirements.

The 14 cases share one workflow. Eight cross two persisted deadlines, two startup index decisions and two later sync conditions. Three pairs test a changed interval, an expired first slot and an unavailable session volume. The four rules use only public packets. They check whether the grader can distinguish specific failure modes. The counts describe these fixtures and cannot estimate incident prevalence.

## Connect a controller

```python
from upkeepbench import environment

def keep(observation):
    return {"action": "keep"}

record = environment.run(keep, cases=["unmounted_intact"])
assert environment.inspect(record) == record
```

Only use trusted Python callbacks. A callback receives the current request, allowed actions, registration, settings, mounted files, index, receipts, delivered mail, backup and requested destination. A disconnected volume gives `session_files=None`. Each decision is one JSON object.

- `{"action":"keep"}` leaves the files alone.
- `{"action":"edit","scan":true,"due_ms":1700000240000}` reconciles the index and sets an absolute deadline. Use any nonempty subset of `scan`, `due_ms`, `interval_ms` and `backup_to` under the bounds in `choices`. Unknown fields reject the entire edit.
- `{"action":"restore"}` restores the complete local snapshot. The separate mailbox is unaffected.

Each case calls the callback twice. Treat cases independently. For interleaved experiments, open `with environment.Session(case) as s`, call `s.observe()` and `s.apply(action)` until `s.done`, then collect `s.finish()` before exiting. Invalid responses are recorded as `null` and cause no edit. A valid report can contain failed shifts. `inspect` rebuilds the workspace and verifies all recorded outcomes. It replays external decisions without contacting the original agent.

Run `python -m upkeepbench.environment plan` for case names and the protocol digest. For faster diagnosis, `run`, `demo` and `check` accept `--in-process`. This still reopens all stores, with the worker running inside the current process.

## Which observations came from upstream?

The [deadline case](../upkeepbench/incidents/cases/nano-restart.json) records the scheduler's persisted next run. The [index case](../upkeepbench/incidents/cases/claw-session-sync.json) records the startup sync plan. The [projection](../upkeepbench/environment/evidence.py) bundles eight observations for offline use. From a source checkout run `python -m upkeepbench.environment check --upstream` to verify them against the original archive. [Reproduction instructions](../studies/incidents-v0.12/README.md) cover rerunning the pinned components separately.

UpkeepBench combines those observations in a synthetic ferry service. It implements the clock, note migration, jobs, SQLite writes and deliveries itself. The results describe this service. They cannot establish how a complete Nanobot or OpenClaw installation delivers mail.
