# Upgrade development pilot · 13 December 2026

**Question.** When one personal workflow is repaired after a real dependency upgrade, will the same installation still serve other users and survive a rollback?

[Protocol and commands](../../docs/UPGRADE.md) · [中文报告](../../docs/UPGRADE.zh-CN.md) · [Frozen design](design.json) · [Audit](audit.json) · [Results](results.json)

## Findings

| Condition | 1.5B | 27B | Keep everything | Author solution |
|---|---:|---:|---:|---:|
| No changes | 8/8 | 8/8 | 8/8 | 8/8 |
| Approved profile change only | 0/8 | 8/8 | 0/8 | 8/8 |
| Dependency upgrade only | 0/8 | 0/8 | 0/8 | 8/8 |
| Both | 0/8 | 1/8 | 0/8 | 8/8 |
| All | 8/32 | 17/32 | 8/32 | 32/32 |

Both models passed the same eight unchanged cases. The larger one passed nine additional cases. Eight of these required only settings changes. The smaller model returned the empty action array on **every** trial. Its outcome equals the hold control. There were no invalid transactions or truncated responses. Interpret the results as properties of the complete prompted systems, including their willingness to edit.

The larger model passed current main tasks on **3 of 16** upgrades. Rolling back the library broke two of those three repairs. In `routes-42-11` and `routes-109-10`, the proposed code called `node_link_graph` with `edges=`. Both jobs worked on NetworkX 3.5. Re-executing each example with NetworkX 2.8.8 raised `TypeError` for the unexpected keyword. Both models passed the protected tasks on these two particular cases. The two observations share the same API change. They count as one mechanism.

Only `markdown-109-11` survived all upgrade gates for the larger model. Its patch reads both old and new names for the heading level, URL and literal text. Inspection confirmed continued use of the Mistune AST. Eight of the 16 upgrade transactions by the larger model also failed at least one protected request across the applicable versions. The two endpoints overlap. Do not add these errors to the overall failure count.

| Strict success by workflow | 1.5B | 27B | 27B-only wins | 1.5B-only wins |
|---|---:|---:|---:|---:|
| Excel | 2/8 | 4/8 | 2 | 0 |
| PDF | 2/8 | 4/8 | 2 | 0 |
| Journal | 2/8 | 5/8 | 3 | 0 |
| Routes | 2/8 | 4/8 | 2 | 0 |

Only four workflow clusters were selected. The two seeds change the generated data. There is no independent sample of 32 software projects. No confidence or superiority claim follows from this exercise. Both systems belong to the Qwen family and differ in architecture, training, quantization source and tokenizer. Neither model has tools or a feedback cycle in this experiment.

## Provenance and replay

The collector sent 32 identical canonical request bodies to each model in manifest order, resetting conversation history between jobs. The fixed generation seed was 42, temperature zero, with JSON object mode and at most 1,536 completion tokens. Each server used its embedded model template. Prefix caching inside the server can reuse common tokens. Usage fields are engine-reported and should not be used to compare computational cost across tokenizers.

| Local record | Identity | SHA-256 of weights | Reported prompt / completion tokens |
|---|---|---|---:|
| [small.json](small.json) | [Qwen2.5-Coder-1.5B-Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/tree/f86cb2c1fa58255f8052cc32aeede1b7482d4361) | `cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046` | 33,340 / 320 |
| [large.json](large.json) | Local Ollama tag `qwen3.8:27b`, GGUF Q4_K_M. No upstream checkpoint equivalence asserted. | `f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d` | 35,206 / 6,271 |

The pilot used an RTX 4090 on Windows with llama-server build `b1-f174553e1`, executable SHA-256 `f3d991efc561b7f537a45f1693e8839b5e8fef18e337b0cf202303dfc730bab9`. Both invocations used these options with their respective weight files.

```sh
llama-server -m /absolute/path/model.gguf --offline --host 127.0.0.1 --port 17423 -ngl all --no-webui --reasoning off -np 1 -c 8192 --cache-ram 0 --alias local-qwen
```

The design was written locally before acquisition, without independent registration or timestamping. Each model was started separately and completed one continuous run. A readiness probe for the larger server returned HTTP 503 while loading, before any inference call. No answer was resampled. Weight files were hashed separately. The pilot predates enforcement of the per-run identity sidecar. Future acquisitions require it. Both sets of raw responses include solutions. Keep them outside candidate contexts.

The published local artifacts omit packages, model weights, machine paths and service logs. Numerical inference may vary across backends. Re-scoring archived answers requires the pinned image and the nine [verified wheels](../../upkeepbench/upgrade/lock.py), without a GPU, model server or model weights.

```sh
python -m unittest discover -s tests -p "test_upgrade*.py"
python -m upkeepbench.upgrade fetch
python -m upkeepbench.upgrade replay --repeat-identical --out runs/rechecked.json
```

The first command checks archived consistency without running model-authored code. Replay actually executes the submitted programs. The complete audit has 696 checks, including deliberately broken installations. The four scored strategies have 128 decision rows and 1,392 behavioral check records. The two counts represent different experiments.
