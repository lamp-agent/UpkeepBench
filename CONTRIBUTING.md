# Contributing a maintenance incident

UpkeepBench is a public development preview. [Open an issue](https://github.com/lamp-agent/UpkeepBench/issues/new)
to report a reproducible failure or propose a public example. For a code or
fixture change, open a pull request with the expected behavior and test results.
Keep prospective blind cases out of issues, pull requests and shared logs.
Do not include real mail, user identifiers, credentials, proprietary logs or
production database contents.

The project's original code and fixtures use [Apache-2.0](LICENSE).
The archived model responses provide evidence for reproducing the studies.
The repository does not bundle third-party packages or model weights.
For adapted material, identify its source and explain your right to share it.

## Check a change locally

Use Python 3.10 or later from the checkout. Keep generated reports in `runs/`.
Run `python -m unittest discover -s tests` and the affected study's replay.
If the change affects archived work, preserve the historical design and receipts.
Give the new protocol its own record. Link measured differences to a business
outcome such as a later duplicate or a teammate's overwritten setting.

The [release inventory](docs/RELEASE.md) tracks code, examples and public
evidence. Stage the reviewed changes, then generate a proposed inventory with
`python scripts/protocol_lock.py --out runs/proposed.json`. Compare it with
`upkeepbench/release/protocol.json`. Include the reviewed inventory in the
same pull request and run `python scripts/protocol_lock.py --check`.
The two identifiers separate changes to the evaluation from changes to the
public distribution. No private case or review material belongs in the lock.

## Decide which evidence can be public

Start with the [source inventory](docs/CASEBOOK.md) to check whether a proposed
change already appears in a study. Identify the upstream event and affected
workflow. A different prompt, runner or software version can add evidence about
an existing case without creating a new independent incident.

Run the [case intake checks](docs/INTAKE.md) locally before considering a
held-out evaluation. The public [sample inventory](examples/contributions/manifest.json)
contains only development cases. Keep materials, identifying records, reviewer
notes, local plans and commitment openings with the authorized custodian.
Only propose a public example when the material and its reuse terms permit it.

## A memory maintenance case

Use the [adapter guide](studies/memory-v0.12/GUIDE.md) and the
[small client](examples/memory_client.py) to try a controller locally.
Start with an existing service and run the [offline simulator](upkeepbench/memory/reference.py).
Use the pinned Docker worker to check the resulting file operations.

For a new case, show what the assistant actually saved and what would
have happened without that write. Include a legitimate lasting change
that must survive the proposed fix. Give a second person a later edit.
If opposite instructions can yield identical observations, count how
often any deterministic decision could be correct on those inputs.
Keep new cases separate from the [frozen study](studies/memory-v0.12/DESIGN.md).
Share aggregate counts and a small public example. Check any response
text before attaching a report.

```sh
python -m unittest discover -s tests -p "test_memory*.py"
python -m upkeepbench.memory check
```

## A historical regression

Start with [one existing change](upkeepbench/incidents/cases/nano-memory.json)
and its [probe](upkeepbench/incidents/probes/nano-memory.py). Include a link to
the original change, full commit IDs, the exact source paths and a small input
that fails before the change. Add a nearby healthy condition. Specify which
observable fields differ in the historical failure and which must stay intact.
Use the same probe and inputs for both revisions.

Report what ran, including any import placeholders, and where the observation
ends. A plan to write an index and a verified write on disk answer different
questions. Preserve old results when an interface changes. Include the
unsuccessful attempts when you publish a new dependency profile.

Use the [incident guide](studies/incidents-v0.12/README.md) to run a pinned
comparison. Submit new examples separately from frozen panels so reviewers
can reproduce them before they enter a new version.

## A useful case

Start from a recurring job that once worked. Describe what the owner
requested, what changed, what the assistant could know at the time and
which unrelated jobs must keep working. The strongest contributions
separate a lasting change from a temporary exception with an identical
observed complaint. Include a plausible quick fix that appears to work and
a future job that exposes it.

Record the following with each proposal.

| Field | Evidence to retain |
|---|---|
| Origin | Author, synthetic or adapted, source revision, permission to redistribute, redaction review |
| Independence | Upstream application, change family, links to any related development examples |
| Inputs | Effective dates, allowed files, ordinary task, visible records and prior receipt |
| Outcomes | Hand-derived expected output for original, future, unaffected and recurring jobs |
| Controls | Healthy and transient worlds, reviewed reference edits, incomplete fix and reason for failure |
| Review | Ambiguities, alternative correct implementations, reviewer, rejected conditions and rationale |

## Contributing to Relay

Start with the [Relay protocol](upkeepbench/relay/protocol.py) and
[example client](examples/relay_client.py). For a new service, describe
which old behavior must survive a worker upgrade, which owner settings may
change and which peer jobs must still succeed. Include an order that exposes
an incomplete repair even when the visible first order passes.

Run these checks from the repository root with Python 3.10 or later.
They use the archived records and do not require a model or Docker.

```sh
python -m unittest discover -s tests -p "test_relay*.py" -v
python -m upkeepbench.relay check
```

The study binds the protocol and service definitions to their original
digests. Put changes to a frozen task in a new study version so that readers
can still replay the original decisions.

## Contributing to Watch

Use the [Watch protocol](docs/WATCH.md) and [migration data model](upkeepbench/upgrade/spec.py).
Choose a documented upstream change. Build a self-contained recurring job
whose expected values can be calculated independently. Derive both profiles
from exactly the same requests. Include unrelated jobs, an original skill,
a compatible reference and separate memory and binding changes. Verify both
versions with the fixture audit. Inspect the original error to make sure the
breakage comes from the intended change. Include the source and limitations.

Keep evaluation cases in a separate custody location. Share only a commitment
until they are retired. Existing development and internal pilot cases are
ineligible for a fresh blind comparison.

## Lab implementation and checks

1. Read [the contract](upkeepbench/lab/spec.py) and [the Lab guide](docs/LAB.md).
   Use a separate generator with local, deterministic randomness. Never use
   the candidate program to generate expected outputs.
2. Keep every workflow in exactly one split. Generate all six branches.
   Every batch runs from JSON input with only the three installation files.
   Keep references, labels, private checks and results inside the evaluator.
3. Write at least one mutation test. The weak fix should pass the visible
   replay and fail on a new job. Test an equivalent implementation too.
   Verify that the untreated task preserves the protected workloads.
4. Treat an executed program, including any proposed fixture, as code
   requiring review. Never run unreviewed programs using the host fixture
   path. Check the [execution limits](docs/LAB.md#deployment-limits).
5. After review, run the full tests and both evaluator audits. Use fresh
   output paths. Keep study manifests versioned. Preserve earlier results
   if the tasks, budgets or probe batteries change.

```sh
python -m unittest discover -s tests -v
python -m upkeepbench.lab audit --workers 4 --report runs/review-base.json
python -m upkeepbench.lab audit --stress --workers 4 --report runs/review-extra.json
```

Report the smallest reproducible failure, Python version, panel digest,
seed and case ID. Explicitly distinguish observed behavior from inferred
causes. Do not copy an entire private run into a public report.
