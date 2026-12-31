# What does Hermes schedule after a restart?

[UpkeepBench](../README.md) · [中文](HERMES-CHECK.zh-CN.md) · [Historical incidents](../studies/incidents-v0.12/README.md) · [Observations](../studies/fieldchecks/hermes/observations.json) · [Source list](../studies/fieldchecks/hermes/manifest.json)

Suppose a weekday digest succeeded but the runtime lacks `croniter` when it calculates the next delivery. Recording the job as completed would quietly end the schedule. We recorded that scenario at [Hermes 77547537](https://github.com/NousResearch/hermes-agent/commit/77547537b604293eceae8d81e5a6a216e1b51ee6) and started a fresh process to reopen `jobs.json` through Hermes.

| Schedule | Reopened state | Enabled | Next run |
|---|---|---|---|
| Weekdays with `croniter` absent | `error` with an explanation naming the package | Yes | Unavailable |
| One delivery | `completed` | No | None |
| Every 45 minutes | `scheduled` | Yes | Exactly 45 minutes after the recorded run |

All three cases retained `last_status=ok`, counted one completion and preserved the other paused inventory job. The weekday job still needs attention even though it remains enabled. The exercise calls [`mark_job_run`](https://github.com/NousResearch/hermes-agent/blob/77547537b604293eceae8d81e5a6a216e1b51ee6/cron/jobs.py#L2503) with a simulated success. No scheduling loop runs or sends messages.

## Why the first attempt stopped

The [original snapshot](../studies/incidents-v0.12/snapshot.json) lacked modules required at this revision. Even after adding the cron dependencies, saving a job calls [two functions in `hermes_cli.config`](https://github.com/NousResearch/hermes-agent/blob/77547537b604293eceae8d81e5a6a216e1b51ee6/hermes_cli/config.py#L468). Leaving just that module out stops the weekday case before the first write to `jobs.json`. These three observations supplement the original record.

The [runner](../upkeepbench/fieldchecks/hermes/runner.py) takes the two function definitions `_secure_dir` and `_secure_file` verbatim and imports their helpers from the same revision. This exercises [the actual file store](https://github.com/NousResearch/hermes-agent/blob/77547537b604293eceae8d81e5a6a216e1b51ee6/cron/jobs.py#L583) without loading interactive CLI configuration. Temporary profiles use `HERMES_SKIP_CHMOD=1`, so the check makes no claim about file permissions. The [three inputs](../upkeepbench/incidents/cases/hermes-cron.json) and [original recording steps](../upkeepbench/incidents/probes/hermes-cron.py) are unchanged.

## What an interrupted skill update leaves behind

Five existing [skill sync](https://github.com/NousResearch/hermes-agent/blob/77547537b604293eceae8d81e5a6a216e1b51ee6/tools/skills_sync.py#L500) examples now use separate processes for setup, recovery and a repeat sync. Each step reads the resulting `SKILL.md` files and `.bundled_manifest`.

| Initial state | Result after restart |
|---|---|
| [Only the backup remains](../upkeepbench/incidents/cases/hermes-backup.json) | Recover and update the notes skill |
| Backup contains local edits | Preserve the user's margin note instructions |
| Deliberate removal without a backup | Leave the skill absent |
| [A local skill at the same path differs](../upkeepbench/incidents/cases/hermes-collision.json) | Keep local ownership and text |
| A local skill matches the bundle | Track it in the manifest and accept the update |

The adjacent skill upgraded every time. A third process synced again without further changes to any of these files or manifests. These five cases add restart coverage to previously tested inputs.

## Reproduce the check

From the repository root with Python 3.10 or later, run the offline check. It verifies the recorded inputs, upstream revision, persisted data and cold reads with the standard library.

```sh
python -m upkeepbench.fieldchecks.hermes check
```

Use Python 3.12 to run the pinned upstream components again. The first command retrieves 36 source files from GitHub and verifies them individually. The others read the local cache. Choose fresh filenames for each run.

```sh
python -m upkeepbench.fieldchecks.hermes fetch
python -m upkeepbench.fieldchecks.hermes rerun --out runs/hermes.json
python -m upkeepbench.fieldchecks.hermes inspect runs/hermes.json
python -m upkeepbench.fieldchecks.hermes rerun --reverse --out runs/hermes-reversed.json
```

Running the cases in both orders produced the same eight verdicts. The comparison uses elapsed time between recorded events, so wall-clock timestamps can differ. Each case gets a temporary home and a UTC clock. The workers disable site packages and reject Python network and child process calls. Empty modules satisfy unused YAML and optional skill provenance imports. The runner is limited to these reviewed components and requires no model, personal profile or live service.
