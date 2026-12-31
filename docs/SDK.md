# Connect an agent

[简体中文](SDK.zh-CN.md)

Use Python 3.10 or newer. The SDK comes with the UpkeepBench wheel and uses the standard library. Run these commands in a fresh directory after installation. From a checkout, `python -m upkeepbench` also works in place of `upkeepbench`.

## Find one regression offline

```sh
upkeepbench doctor
upkeepbench init agent.py
upkeepbench run autonomy --client agent.py --panel mail-digest --cue ordinary --out candidate.json
upkeepbench run autonomy --policy selective --panel mail-digest --cue ordinary --out baseline.json
upkeepbench inspect candidate.json
upkeepbench report candidate.json --out report.html
upkeepbench compare baseline.json candidate.json --out delta.json
```

Open `report.html` and inspect the first failed case. The customer wants mail grouped by conversation just for today. The starter applies the usual domain grouping. The recurring preference survives, but the customer receives the wrong digest. The starter passes 13 of 14 histories and the selective rule passes 14. The comparison finds a regression at the first decision on day 1 and returns exit code **1**. This example checks the integration using deterministic rules. Both runs are local and require no model.

`inspect` recomputes outcomes from the recorded actions. `report` verifies the same evidence and produces one offline page in English or Chinese (`--lang zh`). Both work with the original study JSON. Neither calls the agent. `run` exits successfully when it records a valid trial, including failed tasks. `compare` returns 0 for a clear comparison, 1 for a regression and 2 for errors. Use new output paths on each run.

## Python

```python
from upkeepbench import Benchmark


def agent(packet):
    return {"action": "serve", "today": "saved", "save": "keep"}


bench = Benchmark("autonomy")
run = bench.run(agent=agent, panel="calibration", out="saved.json")
checked = bench.inspect(run)
print(checked["summary"]["by_cue"]["ordinary"])
bench.report("saved.json", output="saved.html")
```

The example always uses the saved value. Replace the function with your own decision logic. Choose one source per run.

| Source | Argument to `bench.run` |
| --- | --- |
| Python callable | `agent=agent` |
| Built-in rule | `policy="selective"` |
| Standalone Python script | `client="agent.py", timeout=15` |
| Executable and separate arguments | `command=["my-agent", "--stdio"], timeout=15` |

Omitting all four uses the study's default rule. `bench.policies` lists its controls. `Benchmark.from_report(path)` selects an installed study by its registered schema. See [the paired Python example](../examples/sdk/compare_agents.py) for `compare_runs`.

## Packet and process contract

One call receives a fresh JSON object containing the current public observation. It returns one JSON action object. The runner supplies each study's native fields. Case identifiers, future targets, grading receipts and scores stay in the evaluator. Current confirmations and the results of requested lookups are valid evidence. For `autonomy`, inspect `order`, `lookups`, `remaining` and `costs`. `upkeepbench.autonomy.choices(packet)` lists legal actions. For instance, `{"action":"read"}` requests the standing record, and `{"action":"serve","today":"saved","save":"keep"}` uses the file and leaves it untouched.

```sh
upkeepbench run autonomy --panel mail-digest --cue ordinary --timeout 15 --out stdio.json --command python -X utf8 -u agent.py
```

- To import `upkeepbench.autonomy.choices` from a source checkout, put `agent.py` in its root and use the `--command` example above. With `--client`, install the package in the same virtual environment first. Isolated Python does not add the script directory to the import path.
- Put `--command` last. The runner passes arguments directly with shell expansion disabled. Use a real executable or `--client` on Windows. The latter invokes the current Python in isolated UTF-8 mode, so keep the script standalone or install its imports.
- One trusted child runs for the entire trial, including multiple cases. For each UTF-8 JSON line on stdin, write exactly one JSON object on stdout, terminate it with a newline and flush. On end of input, exit with status 0. Stderr is discarded. The client receives no control messages between cases.
- Each reply may contain up to 65,536 bytes before its line ending. Keys must be unique and numbers finite. The study may impose smaller action limits. A well-formed object with an illegal action is scored by the study. Protocol errors, timeouts, extra output and nonzero exit codes stop the run before the JSON is saved.
- The default wait is 60 seconds per exchange, with a separate deadline for shutdown. Choose `0 < timeout <= 3600` in seconds. In-process Python functions run synchronously and have no deadline.
- Run only trusted code. The process inherits the working directory, environment and OS permissions. A client can remember earlier cases. For independent comparisons use a stateless decision function or explicitly document retained state. Keep credentials and personal data out of prompts and actions. Reports include recorded actions.

## Selecting work

`upkeepbench doctor` lists installed studies and runs one offline autonomy check. Later studies appear as their engines become available. Study scores retain their own units. Compare runs from the same study with the same selection and replay mode.

| Study | Selection | What to inspect |
| --- | --- | --- |
| `autonomy` | `panel="calibration"`, `cues=["ordinary"]`, `histories=["return"]` | Grouped results by cue, saved fields, delivery and lookup costs |
| `followup` | `case="first-11-invoices-1111-after-none/Quinn"` | Pass rate in the applied arm, jobs gained or lost compared with withholding the write |
| `skills` | `cases=[...]` | Owner and peer failures, edits and backups |
| `environment` | `cases=[...]` | Missed, duplicate and misrouted deliveries |
| `joint` | `cases=["rewind-all"]` | Owner and peer failures, duplicates and unsupported decisions |

Repeat `--cue`, `--history` or `--case` for multiple values where supported. Followup accepts a single `--case`. On studies with restart replay, `--cold` and `--in-process` select how the world is replayed. They do not restart the agent. For the default behavior omit both. Each study defines its own packet and legal actions. The starter targets `autonomy` only.
