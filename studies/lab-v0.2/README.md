# Lab v0.2 local study

**Contains solutions.** Keep these files and reports out of the solver's working context. All user data and application records in this study are synthetic. The three JSONL files hold the exact ordered actions per job. Jobs are sorted by ID for portability. [Results](results.json) records submission, panel, check and outcome digests, macro estimates, the matched contrast, audit counts and separate recovery summaries. Reports use the 42 seed throughout.

## Re-score without any model

Use Python 3.10+ and Linux Docker containers from the repository root. The evaluator never pulls an image automatically. On a fresh host, provision the pinned image once if needed.

```sh
docker pull python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
python scripts/reproduce.py --out runs/check-one --workers 4
python scripts/reproduce.py --trial all --out runs/check-all --workers 4
```

The first replay checks the local model with records on the extended battery. The second covers all eight conditions. Both require new output directories. Each run compares the archived SHA-256 of every action file and a digest over job IDs, validity, pass/fail, changed files and per-probe outcomes. Model generation and grading time are excluded. Compare the matched local runs and inspect failures with

```sh
python -m upkeepbench.lab compare runs/check-all/qwen-full-extended42.json runs/check-all/qwen-ablated-extended42.json --report runs/check-all/records.json
python -m upkeepbench.lab audit --stress --report runs/check-all/audit.json
python scripts/report.py --out runs/check-all/study.html --audit runs/check-all/audit.json --runs runs/check-all/qwen-full-extended42.json runs/check-all/qwen-ablated-extended42.json runs/check-all/pilot42.json runs/check-all/pilot-single_layer42.json runs/check-all/pilot-ephemeral42.json runs/check-all/pilot-extended42.json
```

See the [Lab guide](../../docs/LAB.md) before running candidate code. Do not execute archived edits directly on a host. Replaying reports does not establish the provenance of a solver. Recovery is a separate [controlled experiment](../../docs/RECOVERY.md).

## How the actions were obtained

**Pilot.** Six separate sessions of the same assistant received one form each. Each saw 12 unrelated jobs, the offline instructions and the task of writing JSONL without trying answers or inspecting the evaluator. This was an internal pilot. A stable model snapshot, token budget and an independent audit of session isolation were unavailable. The original forms had a shorter offline format explanation. A subsequent documentation edit explicitly explained write, revert and hold. Pilot actions are preserved exactly. The single-layer and ephemeral conditions replay the same submitted actions while changing the evaluator. They do not measure fresh agent attempts under those constraints.

**Local model.** The locally stored model tag was `qwen3.8:27b`, labeled Q4_K_M. Its Ollama manifest identifies the GGUF layer as `sha256:f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d`. This identifies the local artifact, without independent publisher verification. We used the local llama-server binary reporting 0.7.0-dev / f174553e1, CUDA on a single RTX 4090, a context size of 8192, one slot, reasoning off and the model's embedded chat template. The runtime logged unused extra tensors during loading. The host used Windows and Python 3.12.10. No weights or inference binaries are included.

[local_forms.py](../../examples/local_forms.py) sends a separate chat request per job to an already running loopback service. It removes the ID from the input, enforces JSON object generation, and requests temperature 0, seed 42, up to 1536 generated tokens. No answer retries, previews or model-written explanations. The two full passes used the same settings, records first. The second run removed read-only files. The request and raw content digests, timing and token counts provided by the server are preserved in the usage files. Parsed actions that lack a terminal operation remain in the denominator as invalid submissions.

To repeat generation on an operator-supplied compatible local server, using `local-qwen` as the served alias and port 17423, run

```sh
python -m upkeepbench.lab export runs/forms-with
python -m upkeepbench.lab export runs/forms-without --no-records
python examples/local_forms.py runs/forms-with runs/model-with --port 17423 --model local-qwen
python examples/local_forms.py runs/forms-without runs/model-without --port 17423 --model local-qwen
python -m upkeepbench.lab score runs/model-with/answers.jsonl --label local-rerun --stress --report runs/with.json
python -m upkeepbench.lab score runs/model-without/answers.jsonl --mode no_records --label local-rerun --stress --report runs/without.json
```

Generation can vary across runtimes and hardware. Do not compare the pilot and local model as if their context, prompts and budgets were matched. The extra stress checks were designed after the pilot, with some former pilot contributors involved, and are exploratory. The more defensible within-model contrast concerns the availability of records. Withholding records can make some jobs indistinguishable, so the result measures information availability as well as reasoning.
