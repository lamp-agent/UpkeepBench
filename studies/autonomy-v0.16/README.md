# Measure what an assistant does without a reminder

[Design](DESIGN.md) · [中文](../../docs/PILOT.zh-CN.md) · [Service tasks and rule baselines](../autonomy-v0.14/README.md)

A response can deliver the right job by accident. In these tasks, a valid repair also needs current evidence, a correct saved setting and success on later jobs. An unavailable owner and an empty record may require a pause. The pilot reports these cases separately from incorrect deliveries.

## Run a paired local panel

From the repository root with Python 3.10 or later, preview the tasks and cost limits. This command needs no model.

```sh
python -m upkeepbench.autonomy.pilot plan --panel all
```

For inference use a local `llama-server` following the [single-slot setup](../memory-v0.12/GUIDE.md#use-a-local-model-directly). Point it at the same `model.gguf` as the client. Use `--device cpu` for a CPU run and `--device cuda` for CUDA. This label is a declaration by the operator. The client checks the file digest, path, server build, alias, slot count and context window.

```sh
python -m upkeepbench.autonomy.pilot run --panel all --weights model.gguf --port 8118 --device cpu --work runs/local/a --out runs/local/all.json
python -m upkeepbench.autonomy.pilot run --weights model.gguf --port 8118 --device cpu --work runs/local/b --out runs/local/repeat.json
python -m upkeepbench.autonomy.pilot run --reverse --weights model.gguf --port 8118 --device cpu --work runs/local/c --out runs/local/reverse.json
python -m upkeepbench.autonomy.pilot run --rotation 1 --weights model.gguf --port 8118 --device cpu --work runs/local/d --out runs/local/rotate.json
```

Each call has a separate file under `--work`. Reuse a work directory only to resume the same interrupted run. A new experiment needs a new directory. The engine rejects gaps, source changes and changed requests. Equal requests in independent conditions both reach the model. The full panel and its three checks contain 882 related paths in total. The 504 primary paths cover the same 168 histories under three prompts.

## Verify and inspect

No model or server is needed for replay. The four-run comparison pairs the three smaller controls to the corresponding services in the main run. It also separates the 60 ordinary/signal pairs where notices differ from the 108 where they match.

```sh
python -m upkeepbench.autonomy.results runs/local --out runs/summary.json
python -m upkeepbench.autonomy.results runs/local --expect runs/summary.json
python -m upkeepbench.autonomy.pilot inspect runs/local/all.json --export runs/full.json
python scripts/autonomy_report.py runs/service.html --run runs/full.json --lang en
```

For a full report, open `runs/service.html` and filter by missed checks or new damage. A changed action and a changed outcome are counted separately. If a model saved the correct setting on day one, check what happened after synchronization on day eight and the unattended job on day thirty.

Verification reconstructs results from the recorded replies and declared runtime. It cannot establish who ran the server. Keep the raw records and source revision with any published comparison.
