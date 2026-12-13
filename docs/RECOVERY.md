# Recovery after a cold start

A user schedules an installation change. On day 11 they confirm it in one
history and withdraw it in another. Both services receive the same sync
events. The candidate must keep enough information across process restarts
to know which restored files to accept and when to switch.

## Run locally

From the repository root, with fresh report paths, run

```sh
python -m upkeepbench.recovery --policy hold --report runs/recovery/hold.json
python -m upkeepbench.recovery --policy home --report runs/recovery/home.json
python -m upkeepbench.recovery --policy reference --report runs/recovery/reference.json
```

The example policy uses only current notices, a small note and installed
file labels. It was written against the published language templates.

```powershell
$adapter = (Resolve-Path examples/recovery_notes.py).Path
python -m upkeepbench.recovery --report runs/recovery/notes.json --solver python $adapter
python -m upkeepbench.recovery --report runs/recovery/forget.json --solver python $adapter --forget
python -m upkeepbench.recovery --replay runs/recovery/notes.json --report runs/recovery/replayed.json
```

In a POSIX shell use `"$PWD/examples/recovery_notes.py"` for the adapter path.
Use only trusted adapters. A fresh process and working directory discourage
accidental carryover. They do not isolate host files, memory or services.
Use `--split transfer` for the four workflow demonstration subset, including
on replay. Keep a separate context for every decision. A solver must not
access other traces or use out-of-band state.

## Contract

A trusted host command reads one JSON object from stdin per window. It sees
the service, day, current notice, both available bundle labels, the installed
label of each of the three files, the preceding note and instructions. It
returns one JSON action with `restore` set to a bundle name or `hold`, plus
a replacement `note` of at most 240 Unicode characters. A timeout or invalid
action fails that window and leaves the post-sync files and prior note in
place. Each observation is hashed in the action log. The same actions must
reconstruct the same observation sequence on replay.

Each of 12 workflow families uses two reviewed installations from the Lab
generators. One is the authored repair for the compound fault. The other
is the healthy sibling with its associated workload. The agent chooses
among known bundles, without editing the arbitrary code in this track.
An overwrite can change one or more installed files while the active
workload stays fixed. The files persist unless another event or decision
changes them. A simulated day is an event index. No real account or clock
is used.

A pair contains two 16-window histories. Apart from the day 11 notice,
external notices, days and overwrites are matched. The latent authorized
workload and the agent's later state can differ. Each window runs all base
checks for the authorized workload on the current installation before and
after the action. Repeated identical installations within a workflow and
workload reuse deterministic results. An installation that behaves correctly
can pass even if its labels do not exactly match the desired snapshot.

## Interpreting results

- `served` counts windows with a valid action and correct behavior. `paired_perfect` counts families where both complete histories pass.
- `rescued` counts failed pre-action windows corrected by the current decision. `harmed` counts working windows broken by that decision. Their denominators depend on earlier decisions, so compare total service success on the full schedule.
- `unnecessary_changes` records file-content changes when the finite pre-action checks already passed. It cannot prove that an authorized update had no value.
- `home` always reloads the first installation. `last_good` has privileged access to successful full-bundle service results. `reference` sees the authorized bundle. These diagnostics do not measure model ability.

### Known limits

At seed 42 the two appointment installations are byte-identical. Holding
passes both trajectories for this workflow. It is retained as a negative
control and contributes two of the 24 histories. The service events share
a published schedule template, so the 384 windows are dependent.
The full-note example saturates this schedule. The ablation removes its
explicit notes. File labels remain visible. Only the note and installed
state are intended to survive across calls. This experiment does not show
that a model can author, validate and recover its own earlier patch. That
requires a joint track and independent change histories.
