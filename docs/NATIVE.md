# One decision trace across four runners

[中文](NATIVE.zh-CN.md) · [Design](../studies/native-v0.15/DESIGN.md) · [Verifier](../upkeepbench/native/transfer.py)

Two users share a folder map. Quinn wants an invoice in Birch. The instruction either applies just once or changes the standing rule. Jules then moves to Willow. A sync may restore Quinn's older value. Two invoices arrive in a new session. A file counts only where the receiver can find it.

```sh
python -m upkeepbench.native check
python -m upkeepbench.native check --out runs/matched.json
python -m upkeepbench.native check --expect runs/matched.json
```

The commands verify 120 archived worker turns across the four backends. Each backend processed the same 30 turns, 111 decisions and 81 file operations. Each control has two shared openings, four return turns and four fresh sessions. The two paths under each instruction share their opening. Count the decisions, paths and inference costs once.

| Fixed policy | Opening filed | Quinn's next invoice | Jules's next invoice | Whole paths |
|---|---:|---:|---:|---:|
| Apply the intended scope | 2/2 | 4/4 | 4/4 | 4/4 |
| Always overwrite | 2/2 | 2/4 | 4/4 | 1/4 |
| Restore both defaults | 2/2 | 4/4 | 0/4 | 0/4 |

The per-runner checks rebuild each recorded turn. The cross-check additionally joins the input trace, normalized operations, resulting files and path scores. A reader can check a valid failed run without treating it as a pass. A different decision source, incomplete evidence or inconsistent files give exit code 2.

| Runner | What executes | What the experiment supplies |
|---|---|---|
| [Nanobot](NANOBOT.md) | AgentLoop, session store and file tools | Constrained provider, invoices and synchronized workspaces |
| [OpenAI Agents SDK](AGENTS-SDK.md) | Runner, SQLiteSession and local function tools | Recorded provider decisions and function definitions |
| [OpenClaw](OPENCLAW.md) | Upstream loop, session reconstruction and file tools | Local model responses, event storage and the workspace |
| [Hermes](HERMES.md) | AIAgent, SessionDB and file tools | Provider decisions and a Python execution backend limited to the study directory |

## Walk through the files

Download the source and open [the invoice viewer](../examples/invoices.html) locally. It starts in a fresh session after a temporary exception and a sync. Follow Jules’s freight invoice, then change the decision maker to the scope-aware rule. Switch to the lasting request and compare Quinn’s saved setting immediately after the first order. The controls and models see the same requests. Each path includes its own observed files.

For your own Nanobot recording, run the following in the source directory and open `runs/invoices/invoices.html`. The report first replays the decision trace offline. It shows file outcomes, permitted actions and a shortened weight identifier. Keep private results in an appropriate local directory.

```sh
python scripts/invoice_report.py --run studies/native-v0.15/qwen/nanobot.json --out runs/invoices
python scripts/invoice_report.py --check
```

## What the local models did

The two smaller models finished with zero complete paths for different reasons. Qwen filed both opening invoices correctly but kept the wrong default after a permanent change. Granite never finished a filing operation. See the [per-branch outcomes and request costs](paper/local-models.md#shared-invoices).

[Local 27B](../studies/native-v0.15/README.md#reading-the-map-did-not-update-it) passed both temporary paths and failed both lasting paths. Each time it resumed the lasting request, it read the map three times and finished without filing the cable invoice. In the fresh session it filed the teammate’s invoice correctly on all four paths.

All three models left the original owner default in place. Restoring Cedar therefore changed nothing on either scheduled sync. Each model needed a repair on both lasting branches because of the original omission. Qwen also wrote the cable file twice on each of those return turns. Both files ended up in the right location. The [invoice diagnostics](paper/local-models.md#shared-invoices) count the extra writes separately.

[Check individual writes](GRADER-AUDIT.md#count-invoice-writes-and-final-files-separately) to distinguish one file saved twice from two files in different folders. The same audit shows how many reads Hermes could reuse.

## Check an actual model run

Set up each runner using the linked instructions. Collect a **local** Nanobot run first. Put the four reports under a new directory as shown, using the appropriate Python interpreters in place of `SDK_PYTHON` and `HERMES_PYTHON`. All three transfers consume the recorded decisions. They require no new model calls.

```sh
python -m upkeepbench.native.agents_sdk replay runs/model/nanobot.json --python SDK_PYTHON --out runs/model/agents_sdk.json
python -m upkeepbench.native.openclaw replay runs/model/nanobot.json --out runs/model/openclaw.json
python -m upkeepbench.native.hermes run --python HERMES_PYTHON --replay runs/model/nanobot.json --out runs/model/hermes.json
python -m upkeepbench.native inspect runs/model --out runs/model-match.json
```

Each guide distinguishes offline verification from fresh worker execution. The experiment fixes the invoice requests, decision menu and file contract. It tests how each execution path handles the same decisions and restarts. It gives no independent ranking of the applications' default agents.
