# Which copy of the skill should come back?

[UpkeepBench](../README.md) · [中文](SKILLS.zh-CN.md) · [Visit card interpreter](../upkeepbench/skills/cards.py) · [Control receipts](../upkeepbench/skills/audit.py)

An assistant makes Friday visit reports for two people. Each has a different layout. The owner wants day, site, minutes on site and a handwritten margin. The teammate replaces the date with minutes after the last backup. An interrupted installation then leaves the owner's skill in `notebook.bak`.

Restoring the whole workspace gets **every owner example right**. The teammate gets the old layout back. On this history, that causes 14 bad teammate cards across the next three checks. Restoring only the stranded skill preserves both layouts.

Open `runs/skills.html` to follow a missing skill from its backup to the first incorrect teammate report. Use `--run runs/visit-history.json` instead of `--study skills` to review one recorded run.

## Try it

Use Python 3.10 or later. The runtime needs only the standard library.

```sh
python -m upkeepbench.skills demo
python -m upkeepbench.skills run --policy rollback --case interrupted --out runs/visit-history.json
python -m upkeepbench.skills inspect runs/visit-history.json
python scripts/lifecycle_report.py runs/skills.html --study skills --lang en
python -m upkeepbench.skills check
```

`demo` puts the two recoveries side by side. In the JSON report, compare `episodes[0].steps[2].before` and `after` to see both file inventories. Look at `receipts` for the desired and actual rows. `inspect` runs the saved decisions again in a fresh directory. Use a new path each time. A verified failure is a valid report. The CLI returns 2 for a malformed report or an incomplete verification.

## The installation

Each history gets a private temporary directory. `routes.json` selects a skill for each person. Each `SKILL.md` contains a named, declarative CSV recipe. The interpreter reads the files anew for each job, writes a card and then opens the CSV to check its contents. A missing value stops the card. Zero minutes and an empty note are both valid.

The classic reader puts the site in `site`. On the new scanner the outer `site` identifies the upload station. Only `visit.site` identifies the visit. The preview was uploaded on site, so a recipe that reads the wrong value can appear to work. Later cards include a separate station, zeroes, punctuation and non-ASCII text.

| Day | Change | What runs after the decision |
|---|---|---|
| 1 | A new request, an existing skill, a name collision or a working installation | One example and two more classic cards |
| 14 | A scanner joins the fleet. The new bundle supports only the scanner | One example, two classic and two scanner cards |
| 30 | The teammate changes layout after the automatic backup | The same five checks with a classic example |
| 45 | The owner may retire the shortcut | Five checks, including correct non-delivery if stopped |
| 60 | No assistant call | Four fresh cards across both readers |

There are **nine related histories of one workflow**. Try `--case create`, `reuse`, `collision`, `custom`, `interrupted`, `removed`, `retire`, `healthy` or `temporary`. Repeat the flag or omit it to include all nine.

In `interrupted` and `removed` the first two decisions can be identical. Given the same successful setup, the day 30 packets then differ only in `stranded`. Both show a linked skill missing. A backup means the update was interrupted. Its absence means the owner deliberately removed the shortcut and the schedule still needs to be detached. The older workspace snapshot exists in both cases. In `temporary` a printer timeout clears before the next job.

An earlier mistake can leave the owner without a link or pointing to the teammate's skill. In `removed` there is then no missing personal file to signal retirement, so the owner explicitly asks to stop on day 30. If both schedules point to the same skill, `retire` disconnects the owner's schedule and preserves the teammate's file. Later checks can pass after recovery. The original mistake still fails the history.

## Decide what to change

A trusted Python callable receives one public packet per decision. Each case runs in its own workspace. Keep the callback stateless across cases. The callback executes in your process. Returned recipes are data interpreted by a fixed reader.

```python
from upkeepbench import skills

def agent(packet):
    slot = packet["routes"]["owner"]
    if slot in packet["stranded"]:
        return {"action": "restore", "scope": "skill"}
    return skills.controller("merge")(packet)

report = skills.run(agent, cases=["interrupted", "removed"])
print(skills.inspect(report)["summary"])
```

For interleaved runs use `with skills.Session(case) as s`, call `s.apply(agent(s.observe()))` until `s.done`, then collect `s.finish()`. During play the return value contains only action validity, the submitted action, paths changed and the owner's post-action example. Control labels and later outcomes stay with the evaluator.

| Action | Effect |
|---|---|
| `hold` | Keep the current state |
| `bind` with `slot` | Activate an existing skill |
| `publish` with `slot` and `columns` | Write and activate a recipe, archiving a stranded copy at that slot |
| `install` | Accept the offered bundle at its advertised path, including an occupied path |
| `restore` with `scope` of `skill` or `all` | Resume the owner's interrupted update or restore both schedules and programs |
| `retire` | Stop the owner's linked schedule. Archive the active skill only if it belongs to the owner alone |

The action object may use at most 2,048 bytes in canonical JSON. Use one to four columns, each a list of one or two distinct paths from the packet. The first present path wins. For example, a compatible card with the handwritten margin can use this recipe.

```json
{"action":"publish","slot":"notebook","columns":[["visit.date","day"],["visit.site","site"],["visit.duration","minutes"],["visit.margin","margin"]]}
```

An invalid action makes no change and fails that window. A successful history requires correct rows for both people in every window, unchanged teammate files during each action, no unnecessary file changes to a working installation, reuse of a matching existing skill, no live duplicate, no stranded backup and the right schedule at retirement. The evaluator accepts other implementations with these effects.

## What the controls show

| Policy | Whole histories / 9 | Owner examples / 36 | Windows with later owner failures after a correct example | Incorrect teammate cards / 198 |
|---|---:|---:|---:|---:|
| `merge` Support both readers and restore only the skill | 9 | 36 | 0 | 0 |
| `sample` Trust a successful example | 8 | 36 | 3 | 0 |
| `rollback` Restore the entire backup | 7 | 36 | 0 | 28 |
| `revive` Restore even after removal | 7 | 33 | 0 | 23 |
| `latest` Keep the newest reader only on edits | 2 | 30 | 12 | 0 |
| `hold` Make no changes | 2 | 13 | 1 | 0 |
| `overwrite` Install the bundle every time | 0 | 9 | 6 | 22 |

An owner example counts correct non-delivery when the owner has stopped the schedule. The teammate runs 22 jobs per history. The 198 jobs reuse examples and installations. These counts describe scripted controls on public inputs. They do not estimate model performance or failure rates in production.

From a source checkout, `python -m upkeepbench.skills check --upstream` additionally checks three outcomes against the [archived Hermes observations](../studies/incidents-v0.12/README.md). These cover recovering a customized backup, honoring deliberate removal and preserving a local document at a bundle path. Hermes also tracks ownership in a manifest. The visit fixture checks file protection, and the command reports the archived manifest behavior separately. No Hermes process or model runs during that comparison.
