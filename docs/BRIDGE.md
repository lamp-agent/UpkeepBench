# Run your own agent on Watch

The [client example](../examples/bridge_client.py) starts a local evaluator and answers a single public request at a time. It needs Python 3.10+, the [pinned container image and wheel cache](WATCH.md) and Docker. Run these commands from the repository root. Pick fresh output names each time.

```sh
docker pull python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
python -m upkeepbench.watch fetch
python examples/bridge_client.py --out runs/hold-agent.json
python -m upkeepbench.watch score --answers runs/hold-agent.json --out runs/hold-results.json
```

Only the setup commands need downloads. The example calls no model, takes no actions and should score **0/32** on strict paths. These commands execute installed workspace programs in containers. Offline evidence verification is available separately via `python -m upkeepbench.methods check`.

## Client contract

Copy the example into your own project and replace `decide(request)`. Change the label to identify your run. Any language can launch the evaluator and exchange UTF-8 JSON lines over two pipes.

```sh
python -m upkeepbench.bridge --out runs/agent.json --label local-agent
```

1. Read exactly one line of standard output. It contains a JSON chat completion request with system and user messages, alias `watch-agent`, a JSON response mode, temperature 0, seed 42 and a completion budget of 1,024 tokens. The benchmark sends no filename outside the simulated installation, branch identifier, expected value table or grader. The service log can include a previous successful result on the visible example.
2. Start a fresh conversation. Route the alias to your own model. Read only this request. In the direct condition keep the system message and decoding settings intact. In a custom system condition disclose any instructions, tools, extra memory, calls or constraints. A stateless adapter must never carry proposal information from one branch to another.
3. Write one line containing a record and flush. Keep the raw answer inside the `content` string. For example, the rule-based control sends this exact record.

```json
{"content":"{\"actions\":[],\"note\":\"\"}","finish":"stop","usage":{"prompt_tokens":0,"completion_tokens":0,"elapsed_ms":0}}
```

4. Return the actual finish reason and nonnegative integer measurements. Only a genuine no-inference control has zero token cost. Count elapsed time in milliseconds. Return incomplete or malformed text as received. The evaluator decides whether to apply it. Do not replace an invalid answer with a second attempt. Each line, including its line ending, is limited to 65,536 bytes.
5. Repeat until EOF and verify a successful exit. The current panel has 112 calls, including two masked observations per workflow. A broken transport aborts the run. A well-formed record with an invalid action is a scored decision. Diagnostics go to standard error. The evaluator writes a completed archive only after all calls and refuses to overwrite an existing file.

Score the resulting archive with `watch score` as above. The score command reruns submitted programs in pinned containers and reconstructs the observation hashes. Keep the archive separate from the client until collection ends. It contains solution-bearing traces.

## Boundaries

This is a development interface. The external client, its isolation, label and telemetry remain the operator's responsibility. The bridge does not start the client or verify its weights. The client can observe order, and a process with repository access could read the answer key. Keep proposals, evaluators, hidden cases and grading outputs isolated in a real challenge. Use trusted participants and reviewed programs only. Container resource restrictions do not make a public arbitrary-code service safe.

For local llama-server acquisition with a checked weight digest, use [Watch collect](WATCH.md). To reproduce the separate template-based controller and paired experiments, see the [Methods study](../studies/methods-v0.6/README.md).
