# UpkeepBench

**Can a personal agent maintain its memory, skills and working environment without breaking someone’s next task?**

[中文](README.zh-CN.md) · [Connect an agent](docs/SDK.md) · [Benchmark card](docs/CARD.md) · [Technical report](docs/paper/README.md) · [PDF](docs/paper/upkeepbench.pdf) · [Reproduce](docs/REPRODUCTION.md) · [CI](https://github.com/lamp-agent/UpkeepBench/actions)

Two people receive visit reports every week. Their assistant updates the shared skill to read scanner cards. The last two weeks go perfectly. Would it still handle an older card after a restart?

Across 13 related histories, two fixed policies make **336 identical correct deliveries** and defer two reports as required. One drops the old reader on day 78. A fresh card on day 90 separates **13/13** complete histories from **0/13**.

[![Visit reports across 13 histories. Both policies handle scanner cards. Only selective can still read the classic cards after restart.](docs/images/joint-readers.png)](docs/images/joint-readers.svg)

## See the failure offline

Open [examples/weekly.html](examples/weekly.html) locally after cloning or downloading this repository. Switch from `scanner-only` to `selective` on the same card. Then choose `rewind-skill` and `delay` to see why day 50 passes and day 57 fails. The page covers all 13 histories. Select **D1** and **D8** in the shortcuts to follow Qwen’s one-week exception into the next delivery.

For the [complete weekly study](docs/JOINT.md), use Python 3.10 or later from the repository root. The commands below need only the standard library. They run locally without a model or account.

```sh
python -m upkeepbench.joint demo
python scripts/lifecycle_report.py runs/weekly.html --study joint --lang en
```

## Test a change to your agent

From the source directory, substitute `python -m upkeepbench` for `upkeepbench` to run offline with a standard Python installation including `sqlite3`. For a standalone command, install with `python -m pip install .` in a virtual environment and run the example in a new directory. Building may require network access. The [offline guide](docs/REPRODUCTION.md) explains how to prepare a wheel.

```sh
upkeepbench doctor
upkeepbench init agent.py
upkeepbench run autonomy --panel mail-digest --cue ordinary --policy selective --out baseline.json
upkeepbench run autonomy --panel mail-digest --cue ordinary --client agent.py --out candidate.json
upkeepbench report candidate.json --out review.html
upkeepbench compare baseline.json candidate.json --out delta.json
```

The starter groups today's mail by domain even when the owner asks for conversation threads just once. It passes **13 of 14** histories. The baseline passes all 14. The last command intentionally returns **1** and identifies the first changed action. Open `review.html`, edit `agent.py` and use new output names. The [SDK guide](docs/SDK.md) covers Python functions and external clients. The [comparison guide](docs/COMPARE.md) explains what each exit code means.

## What to measure

| Question | Evidence to inspect |
|---|---|
| Did a saved preference cause the next mistake? | [Block one field](studies/followup-v0.13/README.md) and follow both workspaces. A day-seven fix can fail again after sync. |
| Will the agent check without a reminder? | [Twelve services](studies/autonomy-v0.14/README.md) compare ordinary requests, warning signs and explicit checks. Count questions and justified pauses. |
| Can a repair hurt a teammate? | [Skill updates](docs/SKILLS.md) pass all 36 owner examples even when a rollback breaks 28 teammate checks. |
| Can a correct delivery turn into a duplicate? | [Queue recovery](docs/ENVIRONMENT.md) checks the actual inbox. Full restore passes every first delivery but only 7 of 14 shifts. |
| Can the same decision run in real frameworks? | [Four runners](docs/NATIVE.md) execute the same invoice decisions using Nanobot, OpenAI Agents SDK, OpenClaw and Hermes. |
| Will a grader catch the wrong fix? | [Grader audit](docs/GRADER-AUDIT.md) compares the verdict with specified outcomes, including 83,810 legal paths through one inventory workflow. |

Read the [recomputed tables](docs/paper/tables.md), [source inventory](docs/CASEBOOK.md) and [study index](docs/STUDIES.md). The [paired analysis](docs/ANALYSIS.md) keeps retries, variants and shared histories together.

## What happened with local models?

Qwen2.5-Coder 1.5B filed both opening invoices correctly. In a fresh session, it sent the teammate’s invoice to the wrong folder on all four paths, even though the saved directory was correct. Granite 3.3 2B used its turn budget reading the map or reached the reply limit. It filed no invoices. Open the [invoice viewer](examples/invoices.html) locally, [inspect the records](studies/native-v0.15/README.md) or [replay the results and costs](docs/paper/local-models.md).

On [12 recurring services](studies/autonomy-v0.16/README.md), Qwen delivered all three jobs correctly in 60 of 168 ordinary histories. In 48 of those it acted without current evidence. Only 12 histories passed. Explicit reminders to check left the count at 12. On the same orders Granite read the archive 187 times with reminders and 99 times without. It passed 15 and 21 histories respectively. Open the [order viewer](examples/orders.html) locally to compare the model and the rules on exactly the same job.

The [weekly recording](studies/joint-v0.20/README.md) shows the cost of storing an exception. Qwen omitted a handwritten note on the one day it was requested. A week later the scheduled job added a note without another model call.

## Release status

**0.23.0.dev2** is a public development preview. Task definitions, answers and recorded decisions are available for inspection. Workflows share components and measure different decisions. Keep the study results separate. The [roadmap](docs/PLAN.md) describes the outside reproduction, unseen cases and real [follow-up evidence](docs/VALIDATION.md) needed for v1.0. The [release checks](docs/RELEASE.md) list missing materials.

Original code, documentation and fixtures use [Apache-2.0](LICENSE). Upstream software and model weights have their own terms. See [Contributing](CONTRIBUTING.md) for public examples and [citation metadata](CITATION.cff) for reuse.
