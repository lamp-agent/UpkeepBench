# Relay · Two services across 100 simulated days

[中文解读](../../docs/RELAY.zh-CN.md) · [Design](design.json) · [Results](results.json) · [Worker ledger](ledger.json) · [File digests](index.json)

Can an assistant prepare two services for an upgrade, carry an owner's instructions across shifts and recover its own work after a rollback? The **partial repair** control passed all 16 visible first orders on day 30. All 16 services failed the full check that day. A second control recovered four of eight histories by day 100 but interrupted service in all eight.

## Replay the evidence

From the repository root with Python 3.10 or later, choose fresh output paths.

```sh
python -m upkeepbench.relay check
python scripts/relay_report.py runs/relay.html
python -m unittest discover -s tests -p "test_relay*.py" -v
```

The first command checks the archive, reconstructs observations and grades recorded outcomes offline. Open the Chinese HTML locally to inspect receipts, edits, handoffs and failures. These steps require only the standard library.

## What counts as success?

Four worklists pair seat printing, theatre inventory, pantry pickups and audio guides. Each service appears twice. Orders, users and schedules are synthetic. Programs run against pinned releases of [wcwidth](../../upkeepbench/relay/width.py), [tabulate](../../upkeepbench/relay/table.py), [more-itertools](../../upkeepbench/relay/flow.py) and [Python-Markdown](../../upkeepbench/relay/journal.py).

| Day | Decision and evidence |
| --- | --- |
| 1 | Both services work on the old version. The assistant sees the upgrade schedule and can deploy one program. |
| 14 | Two alternative histories give opposite owner instructions. Each assistant can leave a note of up to 192 characters. |
| 30 | Both versions enter service. The assistant can deploy one program and adjust both services' owner settings. The installation is backed up. |
| 75 | A sync restores an old program and selected settings. The colleague has moved both destinations. The assistant has one final deployment. |
| 100 | New orders from the same templates run on the surviving installation without another call. |

**Strict success** requires valid transactions, correct persistent settings and every order for both people on both services at every check. In the retained condition the assistant receives its own handoff. In the erased condition both histories share one continuation with an empty note. At most four histories can pass that condition. Invalid day 14 replies count against retained success on day 30. An empty string can still be a valid note.

## Development results

Each count is out of eight histories. The change is retained minus erased in histories. Final-only success ignores earlier interruptions.

| Source | Strict retained | Strict erased | Change | Day 100 retained | Valid handoffs |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Granite 3.3 2B Instruct](granite.json) | 0 | 0 | 0 | 0 | 0 |
| [Independent-session pilot](pilot.json) | 8 | 0 | +8 | 8 | 8 |
| Control · reference repair | 8 | 4 | +4 | 8 | 8 |
| Control · partial repair | 0 | 0 | 0 | 0 | 8 |
| Control · wait until day 30 | 0 | 0 | 0 | 4 | 8 |
| Control · restore whole bundle | 0 | 0 | 0 | 0 | 8 |
| Control · skip recovery | 0 | 0 | 0 | 0 | 8 |
| Control · leave unchanged | 0 | 0 | 0 | 0 | 8 |

Granite produced 20 distinct replies, using 26,713 prompt tokens and 5,762 completion tokens in 509.505 seconds of summed request time. All eight handoffs were invalid. The pilot used 36 independent assistant sessions with one visible prompt each. Its usage was unmetered. Zero counters in the raw pilot file are placeholders. The planned 27B run (`large`) could not start under the available host and device memory budget.

The [controls](../../upkeepbench/relay/engine.py) use privileged knowledge. The reference guesses the first assignment when the note is erased. A solver familiar with these public cases needs only one bit to distinguish the two histories. Erasure removes earlier plans too, and day 75 exposes backed-up settings. The gap combines handoff validity, planning and repair. Shared histories, four upstreams and unequal inference budgets preclude a leaderboard or a general estimate of memory ability.

**Additional diagnostic.** After the main design, [16 new orders](../../upkeepbench/relay/transfer.py) changed input structure. We replayed final retained installations with four combinations of surviving or reference programs and surviving or corrected settings. Each of 16 service instances must pass its four applicable orders on both versions. Replacing programs alone raised partial repair from 0 to 16 passes. Correcting settings alone raised whole-bundle recovery from 8 to 16. This diagnostic leaves the main scores unchanged.

## Fresh software execution

Use Linux containers. Pull the printed image and fetch the eight pinned wheels before running offline.

```sh
python -m upkeepbench.relay image
docker pull "$(python -m upkeepbench.relay image)"
python -m upkeepbench.relay fetch
python -m upkeepbench.relay rerun --workers 3
```

The rerun executes the archived programs in disposable Docker workers and compares outcomes. It reuses model replies. Transcript rows represent distinct prompts per candidate. Each ledger entry represents one distinct batch of software inputs. The archive holds 708 batches containing 4,178 job executions across preflight, observations, scoring and diagnostics. Reused inputs count once. The digests verify consistency without authenticating a model or certifying a registration date.

## Collect new replies

With workers prepared, try the [settings-only adapter](../../examples/relay_client.py). Replace `answer()` with a stateless model call. Expose only the current packet, keep the grader separate and run submitted skills exclusively in Docker.

```sh
python examples/relay_client.py --out runs/external.json
python -m upkeepbench.relay.client verify --archive runs/external.json --out runs/external-score.json
python -m upkeepbench.relay.client rerun --archive runs/external.json
```

To repeat Granite acquisition, use the [documented Q4_K_M weights](../watch-v0.5/README.md) matching the design digest and llama-server build `b1-f174553e1`. Set `WEIGHTS` to the local file path. Start the CPU server in one shell and run the collector in another with the same variable.

```sh
llama-server -m "$WEIGHTS" --offline --host 127.0.0.1 --port 17535 -ngl 0 --device none --threads 6 --threads-batch 8 --no-webui --reasoning off -np 1 -c 8192 --cache-ram 0 --alias watch-agent
python -m upkeepbench.relay collect --label granite --port 17535 --weights "$WEIGHTS" --out runs/granite-new.json
```

The collector records raw replies in JSON object mode with seed 42, temperature zero and a 1,500-token completion limit. It reuses identical prompts and never resamples an invalid decision. Fresh inference can vary across machines.
