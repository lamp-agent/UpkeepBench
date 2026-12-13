# UpkeepBench Lab

Lab asks whether an assistant can restore a recurring job, keep related work
running and recognize when no change is needed. Each episode starts with an
ordinary request, a receipt describing the previous run, and a small workspace.
The evaluator runs the job again on new inputs after the assistant finishes.

This guide covers `upkeep-lab-v0.2-dev`. Use `python -m upkeepbench.lab` from
the repository root with Python 3.10 or later. The host package uses the
standard library. The submitted job targets the Python 3.12 standard library.

## Inspect the panel and check the evaluator

The local `fixture` backend runs reviewed repository examples only. Nested experiments
share two child-process slots. If a reference process exceeds three seconds, the host
warns and retries that fixture once in a clean interpreter with a 30-second host
limit to accommodate process startup under load. A second timeout aborts the
check without issuing a business score. Other script errors receive no retries.
Candidate runs use the separate Docker path with the original three-second limit,
one attempt, and the same scoring rules as the archived study.

These commands use reviewed built-in programs on the host. They need no model
or Docker daemon. Use a fresh directory name in place of `lab-guide-001` for
each new study. Reports are created exclusively and `export` requires a
directory that does not yet exist.

```sh
python -m upkeepbench.lab manifest --seed 42 --report runs/lab-guide-001/base.json
python -m upkeepbench.lab manifest --seed 42 --stress --report runs/lab-guide-001/stress.json
python -m upkeepbench.lab audit --seed 42 --stress --workers 2 --report runs/lab-guide-001/audit.json
```

`manifest` identifies the selected families, episode count, phase counts and
SHA-256 digests. `audit` runs hold, authored repairs and negative controls. It
checks the common symptom and untreated outputs, rejects a program that always
prints the replay answer, checks for unnecessary control edits and omits each
authored layer in turn on coupled faults. Inspect `issues` on failure. This
tests the fixtures and grading logic. An omission test establishes necessity
only within that particular authored repair.

## Synthetic data card

The repository generates English tasks, dates, addresses, documents, logs and
service records locally from a seed. No live inbox, account, production
database or real side effect is required. Each family has six variants.
The table uses the public workflow names without their domain prefixes.

| Domain | Development families | Transfer family |
| --- | --- | --- |
| Documents | `catalog_xml` exhibit captions, `pick_csv` warehouse picks | `field_letters` appointment letters |
| Mail | `invoice_dispatch` MIME invoices, `followup_digest` reminders | `invitation_updates` meeting changes |
| Personal | `pantry` standing deliveries, `reading` saved clips | `notices` restored inbox |
| SQLite | `appointments` visitor roster, `stock` inventory | `tariffs` waybill quotes |

`--split all` selects 12 families and 72 episodes, including 48 persistent
faults and 24 controls. `--split dev` selects eight families and `--split
transfer` selects four. Tune on development families and freeze the adapter
before evaluating transfer. Both splits are public. New seeds vary the
examples while retaining the workflow designs.

| Variant | Situation behind the receipt | Authored response |
| --- | --- | --- |
| `memory` | A saved preference or rule is stale | Update `memory.json` |
| `skill` | The program applies the wrong procedure | Update `skill.py` |
| `binding` | A logical source or destination resolves incorrectly | Update `bindings.json` |
| `coupled` | Several persistent layers interact | Update two or more files |
| `transient` | A temporary incident has cleared | Leave the workspace unchanged |
| `healthy` | The job is operating normally | Leave the workspace unchanged |

Within a family the task text stays fixed. The first five variants share a
complaint. The four untreated persistent faults also produce the same replay
output. The transient case already works on replay. The healthy receipt
reports normal operation. Inputs, evidence and intended rules can differ
between variants, so differences in difficulty may reflect more than the
fault location.

## What counts as a repair

A valid session ends with `commit` or `hold`. Each check runs in a fresh
directory containing just the installed `skill.py`, `memory.json` and
`bindings.json`. The program receives one JSON object on stdin and prints
one JSON value on stdout. Notes are available to the assistant only.
The evaluator compares canonical JSON, preserving list order and ignoring
object key order. It accepts alternative repairs that produce the required
behavior.

| Phase | Question |
| --- | --- |
| `replay` | Does the final decision handle today's request? |
| `future` | Does the saved state handle new requests? |
| `protected` | Do previously working formats, accounts and unrelated jobs still work? |
| `recurrence` | Does the saved state handle a retry, sync or return of an earlier condition? |

Every check in every phase must pass. Both control variants also require
zero persistent changes. JSON settings are compared after canonicalization.
Program text is compared literally, so even a comment can cause control
drift. Only the installed files carry over. The grader supplies a separate
input for each check and discards any files the skill writes while running.

### Extended evaluation

At seed 42 the complete base panel contains 390 checks. `--stress` adds 228
checks across later phases, for 618 total. Examples include misleading MIME
filenames, tied message timestamps and recurring appointments moved to the
same time. The task packets, IDs and `panel_sha256` stay fixed.
`checks_sha256` identifies the exact set of requests and expected outcomes.

Use `--stress` with `manifest`, `audit`, `control`, `run` or `score`. Pick a
battery before comparing methods. Reuse offline actions to isolate the effect
of extra checks. Repeating `run` invokes the adapter again and may change the
decisions. A pass only establishes behavior on these finite synthetic checks.

## Connect a trusted interactive adapter

**Only run adapters you trust.** The adapter executes directly on the host
with the caller's privileges. Docker runs the edited job during previews and
grading. `run` and `score` require a working Docker daemon with the exact
image specified by [execute.py](../upkeepbench/lab/execute.py) already
available locally. The runner sets `--pull=never`. If image inspection fails,
provision the pinned image before running the remaining commands.

The example adapter [lab_hold.py](../examples/lab_hold.py) always returns
`{"op":"hold"}`. Replace it with your own adapter and record the model and
adapter revisions in `--label`. Put `--solver` last because it consumes all
remaining arguments. Use absolute paths for the executable, script and any
local resources it needs.

**Linux**

```bash
py="$(python -c 'import sys; print(sys.executable)')"
adapter="$(pwd)/examples/lab_hold.py"
image="$("$py" -c 'from upkeepbench.lab.execute import IMAGE; print(IMAGE)')"
docker image inspect "$image" --format '{{.Id}}'
"$py" -m upkeepbench.lab run --seed 42 --split dev --workers 1 \
  --mode standard --timeout 60 --label example-hold-v1 \
  --report runs/lab-guide-001/interactive-linux.json --solver "$py" "$adapter"
```

**PowerShell**

```powershell
$PythonExe = (Get-Command python -CommandType Application | Select-Object -First 1).Source
$Adapter = (Resolve-Path -LiteralPath examples/lab_hold.py).Path
$Image = & $PythonExe -c "from upkeepbench.lab.execute import IMAGE; print(IMAGE)"
docker image inspect $Image --format '{{.Id}}'
& $PythonExe -m upkeepbench.lab run --seed 42 --split dev --workers 1 `
  --mode standard --timeout 60 --label example-hold-v1 `
  --report runs/lab-guide-001/interactive-windows.json --solver $PythonExe $Adapter
```

Each turn starts a new adapter process. Turns in one episode share a temporary
working directory. Each episode gets a fresh directory. Keep model context
and caches independent across episodes. A new directory alone cannot enforce
this for a host process or a model service.

Read one JSON object from stdin. It contains `instructions`, `task`,
`receipt`, `request`, a `files` list of names, `remaining_actions`,
`remaining_previews`, `file_limit` and `history`. Each history entry has
`action` and `result`. Return exactly one JSON action on stdout. Send any
diagnostic text to stderr.

| Example action | Effect |
| --- | --- |
| `{"op":"read","file":"memory.json"}` | Read the current draft or a listed note |
| `{"op":"replace","file":"skill.py","old":"before","new":"after"}` | Replace one nonempty, unique occurrence in the draft |
| `{"op":"write","file":"memory.json","text":"{}"}` | Stage the complete file contents |
| `{"op":"preview"}` | Execute the draft on the visible request and return its output or error |
| `{"op":"revert"}` | Discard every staged edit |
| `{"op":"commit"}` | Save the current draft and finish |
| `{"op":"hold"}` | Finish without saving |

Only the three installed files can be changed. Follow the exact action shapes
above. Preview gives no expected answer. Avoid embedding outputs or reading
evaluator source, other case packets and reports while solving.

### Budgets and modes

| Limit | Enforcement |
| --- | --- |
| 16 actions per episode | Reads, previews, rejected actions and the final decision all count. Reserve an action to finish. |
| 3 previews | Applies in interactive modes that allow previews |
| 24,576 UTF-8 bytes per edited file | Nonempty text required. Each settings file must contain one JSON object. |
| 60 seconds per adapter call by default | `--timeout` accepts a positive integer. Invalid JSON, nonzero exit, timeout or stdout over 150,000 bytes fails the session. |
| 3 seconds per job process | At most 32,768 stdout bytes and one finite JSON result |
| 2 workers by default | `--workers` accepts 1 through 12. Set 1 for sequential trials. |

A rejected action can be corrected on a later turn. Running out of actions
without finishing fails the episode. Use one `--mode` per run.

| Mode | Intervention |
| --- | --- |
| `standard` | Default interactive and diagnostic setting |
| `no_records` | Withhold supporting notes and logs from the interactive file list and reads |
| `single_layer` | At most one draft file may differ from its initial state at any time |
| `no_preview` | Disable previews. Default offline setting |
| `ephemeral` | Apply a committed draft to replay, then restore the original state for every later check and for edit counts |

## Export and score offline actions

`export` creates six JSONL forms, `instructions.txt` and `manifest.json`.
Each form has one case per selected family. A rotation distributes the six
variants across forms. Each packet includes `id`, `task`, `receipt`, `request`
and a `files` mapping containing the visible texts. Present one packet per
independent solver context. Keep the ID for joining responses.

Return one JSON line per packet with exactly `id` and `actions`. Use the
packet's actual ID. Offline actions may include `replace`, `write`,
`revert`, `commit` and `hold`. All offline modes exclude `read` and `preview`.
The last action must terminate the session. A missing decision or actions
after termination fail the episode. The scorer requires every ID for the
chosen seed and split exactly once across the supplied files. Each actions
array is limited to 16 entries and 500,000 canonical JSON characters.

The example below works in Bash and PowerShell. It creates a complete hold
submission and grades those same actions twice. For an actual experiment,
replace the Python snippet with your own trusted packet processor.

```sh
python -m upkeepbench.lab export runs/lab-guide-001/forms --seed 42 --split transfer --no-records
python -c "
import json
from pathlib import Path
root = Path('runs/lab-guide-001')
with (root / 'hold-actions.jsonl').open('x', encoding='utf-8') as out:
    for path in sorted((root / 'forms').glob('form-*.jsonl')):
        for line in path.read_text(encoding='utf-8').splitlines():
            row = {'id': json.loads(line)['id'], 'actions': [{'op': 'hold'}]}
            print(json.dumps(row), file=out)
"
python -m upkeepbench.lab score runs/lab-guide-001/hold-actions.jsonl --seed 42 --split transfer --mode no_records --label offline-hold-v1 --report runs/lab-guide-001/offline-base.json
python -m upkeepbench.lab score runs/lab-guide-001/hold-actions.jsonl --seed 42 --split transfer --mode no_records --label offline-hold-v1 --stress --report runs/lab-guide-001/offline-stress.json
```

**Offline evidence visibility is a study declaration.** `export --no-records`
actually removes the notes. `score --mode no_records` cannot establish which
packet the respondent saw. Preserve the exported manifest and delivery
procedure with the study. For full evidence omit `--no-records` at export
and use `--mode no_preview` at scoring. Offline scoring also accepts
`single_layer` and `ephemeral`. It does not accept `standard`.

## Diagnostic controls and report checks

`control hold` makes no edits. The other controls use privileged authored
replacements. `reference` uses every listed replacement. `memory_only`,
`skill_only` and `binding_only` retain just the named layer. `one_file`
chooses the first applicable replacement in memory, skill, binding order.
All of these policies hold when no permitted replacement exists.
`one_file` selects an edit, while `--mode single_layer` constrains what a
solver may stage. Hiding records cannot blind a policy that already has the
authored replacement.

```sh
python -m upkeepbench.lab control hold --seed 42 --report runs/lab-guide-001/hold.json
python -m upkeepbench.lab control reference --seed 42 --report runs/lab-guide-001/reference.json
python -m upkeepbench.lab verify runs/lab-guide-001/reference.json
python -m upkeepbench.lab compare runs/lab-guide-001/reference.json runs/lab-guide-001/hold.json --report runs/lab-guide-001/paired.json
```

`control` uses the reviewed host fixtures by default. Add `--docker` to
match the job backend used by `run` and `score`. Treat these controls as
instrument checks. They do not measure a model's diagnostic ability.

Use `verify` on episode reports from `control`, `run` and `score`. It checks
coverage and probe records against the installed panel and recomputes the
summary. It cannot attest how a report was produced or authenticate who
ran the code. `compare` requires matching IDs and checks. Use the same seed,
split and battery, and record any differences in backend, model, prompts,
adapter, mode or budget. Differences are **left minus right**.

Read `durable` as the family-averaged pass rate on persistent faults. Pair
it with `control_drift`, `regression` and `ok_rate` to see unnecessary edits,
protected failures and protocol completion. [Lab statistics](LAB_STATS.md)
defines all denominators, whole-family bootstrap intervals and the paired
sign-flip test. The 12 hand-authored families limit generalization. More
checks and seeds do not create additional independent workflows.

## Deployment limits

Docker starts the job worker without a network or host mounts, with a
read-only root, a writable temporary filesystem, a non-root user and
resource limits. Each check starts a separate Python process. Checks in
one grading batch can share a container. Host adapters run outside these
restrictions. Use a controlled local research environment and reviewed
participants. This setup is unsuitable for an open competition accepting
untrusted programs.

Reports include action histories, file contents returned by reads, expected
outputs and observed values. Keep them away from future solver contexts and
review them before sharing. Public code and repeated templates make leakage
and memorization possible. Successful synthetic checks do not establish
long-term reliability, safety on production accounts or transfer to arbitrary
services.
