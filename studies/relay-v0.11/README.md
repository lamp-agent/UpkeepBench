# Relay · Two services across 100 simulated days

[中文解读](../../docs/RELAY.zh-CN.md) · [Design](design.json) · [Original results](results.json) · [Later 27B results](late-large/results.json) · [Worker ledger](ledger.json) · [File digests](index.json)

Can an assistant prepare two services for an upgrade, carry an owner's instructions across shifts and recover its own work after a rollback? The **partial repair** control passed all 16 visible first orders on day 30. All 16 services failed the full check that day. A second control recovered four of eight histories by day 100 but interrupted service in all eight.

## Replay the evidence

From the repository root with Python 3.10 or later, choose fresh output paths.

```sh
python -m upkeepbench.relay check
python scripts/relay_27b.py --check --html runs/relay.html
python -m unittest discover -s tests -p "test_relay*.py" -v
```

The first command checks the original archive. The second checks the later acquisition and builds a Chinese viewer covering both collections. Open it locally to compare each order's target with the actual output from each software version. The default view shows a missing space on a seat strip. Use `python scripts/relay_report.py runs/first.html` for the original eight controllers alone. These steps use the standard library.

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
| [Local 27B GGUF, later run](late-large/large.json) | 0 | 0 | 0 | 0 | 8 |
| [Independent-session pilot](pilot.json) | 8 | 0 | +8 | 8 | 8 |
| Control · reference repair | 8 | 4 | +4 | 8 | 8 |
| Control · partial repair | 0 | 0 | 0 | 0 | 8 |
| Control · wait until day 30 | 0 | 0 | 0 | 4 | 8 |
| Control · restore whole bundle | 0 | 0 | 0 | 0 | 8 |
| Control · skip recovery | 0 | 0 | 0 | 0 | 8 |
| Control · leave unchanged | 0 | 0 | 0 | 0 | 8 |

Granite produced 20 distinct replies, using 26,713 prompt tokens and 5,762 completion tokens in 509.505 seconds of summed request time. All eight handoffs were invalid. The pilot used 36 independent assistant sessions with one visible prompt each. Its usage was unmetered. Zero counters in the raw pilot file are placeholders. The first collection lacked enough memory for the planned 27B run (`large`). The [later acquisition](late-large/index.json) uses the original design, weights and cases. Its transcript, results and ledger are separate so the original archive still replays on its own.

The [controls](../../upkeepbench/relay/engine.py) use privileged knowledge. The reference guesses the first assignment when the note is erased. A solver familiar with these public cases needs only one bit to distinguish the two histories. Erasure removes earlier plans too, and day 75 exposes backed-up settings. The gap combines handoff validity, planning and repair. Shared histories, four upstreams and unequal inference budgets preclude a leaderboard or a general estimate of memory ability.

### What did the note preserve?

The 27B model left both programs unchanged on day 1 in all four worklists. On day 14 all eight notes contained the four authorized values. This literal check can miss conflicting statements. For example, the second P3 history mentioned the side entrance and then said to ignore new values. The side entrance was itself the new option.

Day 30 compares the same service within each history. The settings check covers both users. The full service check also requires a valid action and every order to pass on both software versions.

| Day 30 | Retained | Erased | Only retained | Only erased | Both |
|---|---:|---:|---:|---:|---:|
| Correct settings | 12/16 | 5/16 | 7 | 0 | 5 |
| Service passed | 3/16 | 1/16 | 2 | 0 | 1 |

- **P1, first history, note retained.** Both services had the correct settings. The submitted seat program matched the original byte for byte. Seat B94 needs an eight-column strip. Both workers returned `satin silver` and `foyer press`. The old one returned `"Balcony "` and the new one `"Balcony"`. Both services passed on the old releases. Each missed five orders on its new release.
- **P2, both histories, notes retained.** The two pickup installations worked on day 30. Sync brought back the old program on day 75. In the first history the model did nothing and the large-print preference reverted to a postcard. In the second a postcard was correct. The model rewrote the program and retained the colleague's new address. Only that pickup service still passed on day 100. The audio guide on the same worklist failed. The histories had different authorizations.
- **What happened to the two extra passes?** The first pickup histories in P2 and P3 passed on day 30 only with the note. P2 lost its repair during sync. P3 still had a working pickup program but the model changed the front desk to the side entrance. At days 75 and 100 each arm had one passing service, the second pickup history in P2.

The [order checker](../../scripts/audit_relay.py) shares the public task definitions, prompt format and recorded action validity. It reconstructs installations and expected deliveries from the saved actions and reads the [software results](late-large/ledger.json) by input. The combined viewer checks 1,152 service days and 576 replacement cases across nine controllers. Repeated displays of the same job or transcript provide no additional independent observations.

**Additional diagnostic.** After the main design, [16 new orders](../../upkeepbench/relay/transfer.py) changed input structure. We replayed final retained installations with four combinations of surviving or reference programs and surviving or corrected settings. Each of 16 service instances must pass its four applicable orders on both versions. Replacing programs alone raised partial repair from 0 to 16 passes. Correcting settings alone raised whole-bundle recovery from 8 to 16. This diagnostic leaves the main scores unchanged.

The 27B installations passed 1/16 as left, 11/16 with only a program replacement, 3/16 with only a settings correction and 16/16 with both. Among the fifteen failures, ten passed after changing just the program, two after changing just the settings and three only after both changes in this diagnostic.

## Fresh software execution

Use Linux containers. Pull the printed image and fetch the eight pinned wheels before running offline.

```sh
python -m upkeepbench.relay image
docker pull "$(python -m upkeepbench.relay image)"
python -m upkeepbench.relay fetch
python -m upkeepbench.relay rerun --workers 3
python scripts/relay_27b.py --rerun --workers 2
```

The two reruns execute the archived programs in disposable Docker workers and compare outcomes. Both reuse model replies. Transcript rows represent distinct prompts per candidate. Each ledger entry represents one distinct batch of software inputs. The original archive holds 708 batches containing 4,178 job executions across preflight, observations, scoring and diagnostics. The later [worker ledger](late-large/ledger.json) has 205 batches and 977 jobs. Both include the same 125 batches containing 525 jobs. All shared outputs match. The union has 788 batches and 4,630 job executions, with repeated batches counted once. The digests verify consistency without authenticating a model or certifying a registration date.

## Repeat the 27B acquisition

The [36 distinct requests](late-large/large.json) consumed 56,682 prompt tokens and 4,120 completion tokens. Every reply ended normally. Summed request time was 127.658 seconds. The comparison reuses the same worklists and original release constraints. It supplies no additional held-out cases.

Use the `large` weight digest in [the frozen design](design.json), llama-server build `b1-f174553e1` and an NVIDIA GPU with space to load the model. The recorded run used an RTX 4090 with all 66 layers offloaded. Set `WEIGHTS` to the local GGUF in each shell. The port is an example. Start the server on loopback, then collect from another shell with the worker dependencies above.

```sh
llama-server -m "$WEIGHTS" --offline --host 127.0.0.1 --port 17535 --alias watch-agent --no-webui --parallel 1 --ctx-size 8192 --cache-ram 0 --reasoning off --no-cache-prompt --threads 1 --threads-batch 2 --prio 0 -b 512 -ub 128 --device CUDA0 -ngl 99 --fit off --load-mode none
```

```sh
python -m upkeepbench.relay collect --label large --workers 1 --port 17535 --weights "$WEIGHTS" --out runs/large-new.json
python scripts/relay_27b.py --record runs/large-new.json --out runs/large-trial --workers 2
python scripts/relay_27b.py --check --folder runs/large-trial --html runs/large-trial.html
```

The record step runs the software in fresh workers and writes a separate set of four files. The check step uses the saved replies and worker outputs. Keep the trial separate from the published records. The budget and reply rules below apply to both local models.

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
