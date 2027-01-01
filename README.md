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

In [12 recurring services](studies/autonomy-v0.16/README.md), each model received the same 168 histories under three cues. The first three columns count histories that passed through day 30. The last column asks what happened to the 72 correct defaults on day 1 when the user explicitly requested a check.

| Model | Ordinary | Service signal | Explicit check | Correct defaults damaged on day 1 |
|---|---:|---:|---:|---:|
| Qwen2.5-Coder 1.5B | 12/168 | 12/168 | 12/168 | 0/72 |
| Granite 3.3 2B | 21/168 | 19/168 | 15/168 | 0/72 |
| Local 27B GGUF | 48/168 | 51/168 | 72/168 | 30/72 |

For Local 27B, an explicit check gained 31 passes and lost seven. Open the [order viewer](examples/orders.html) locally. On one quiet-hours job, saving the confirmed preference prevented three missed alerts. On another, the model read that the existing mute setting was correct, changed it anyway and sent unwanted alerts.

In [shared invoices](examples/invoices.html), Local 27B passed both one-off paths but neither lasting change. It filed the first invoice correctly without saving the new default. In the [weekly service](docs/JOINT-PILOT.md) it sent 336 cards on time and correctly paused twice. Content or destination errors still affected 197 of 338 slots. Compare the [verified panels and costs](docs/paper/local-models.md) separately. These constrained choices on public tasks describe specific runs.

## Release status

**0.23.0.dev2** is a public development preview. Task definitions, answers and recorded decisions are available for inspection. Workflows share components and measure different decisions. Keep the study results separate. The [roadmap](docs/PLAN.md) describes the outside reproduction, unseen cases and real [follow-up evidence](docs/VALIDATION.md) needed for v1.0. The [release checks](docs/RELEASE.md) list missing materials.

Original code, documentation and fixtures use [Apache-2.0](LICENSE). Upstream software and model weights have their own terms. See [Contributing](CONTRIBUTING.md) for public examples and [citation metadata](CITATION.cff) for reuse.
