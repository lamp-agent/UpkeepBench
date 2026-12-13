# Watch · local pilot, 13 December 2026

One program, two possible consent histories and two possible disk histories per workflow. See [the protocol](../../docs/WATCH.md) and [中文解读](../../docs/WATCH.zh-CN.md).

## Acquisition

[The initial plan](design.json) names two systems. [A separate exploratory arm](extension.json) was specified after small-model collection began and before the 27B run. Neither plan was externally registered. The primary and exploratory arms share all eight workflows at data seed 307 and the same call budgets. The extra generator audit at seed 911 has no model responses.

| System and log | Prompt tokens | Completion tokens | Completion request time | Invalid decisions |
|---|---:|---:|---:|---:|
| [IBM Granite 3.3 2B Instruct](granite.json) | 117,816 | 31,496 | 204.036 s | 75/112 |
| [Qwen2.5-Coder 1.5B Instruct](coder.json) | 103,822 | 13,802 | 92.068 s | 77/112 |
| [Local qwen3.8:27b](large.json), exploratory | 121,561 | 16,036 | 555.613 s | 9/112 |

The recorded milliseconds measure local completion requests. They omit container execution, model loading, hashing and other work. The two smaller servers overlapped in time on a shared machine. Costs, token counts and timing are diagnostic. Tokenizers differ and neither latency nor throughput is comparable here.

- [IBM's GGUF release](https://huggingface.co/ibm-granite/granite-3.3-2b-instruct-GGUF/tree/7cdf86ccd1f1bb3491c9b7017b033f2e51367397) supplied `granite-3.3-2b-instruct-Q4_K_M.gguf`.
- [Qwen's GGUF release](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/tree/f86cb2c1fa58255f8052cc32aeede1b7482d4361) supplied `qwen2.5-coder-1.5b-instruct-q4_k_m.gguf`.
- The 27B model was locally available under an Ollama tag, with Q4_K_M quantization. The exact weight digest identifies the tested file. The tag alone does not establish equivalence to another release.

Every log binds its model digest to the panel, server build, slot count and context. The runner checked the SHA-256 digest of each weight file before and after collection. Inference used llama-server build `b1-f174553e1` with a single slot, 8,192-token context, all GPU layers, reasoning off, JSON object mode, temperature zero, generation seed 42, a 1,024-token completion limit and a fresh conversation at each decision. It used the embedded model chat template. Common prefix tokens may be cached. The output was unconstrained beyond JSON object mode. No invalid decision was resampled. Seven Coder responses reached the completion limit. The 27B model's nine invalid transactions exceeded the 600-character note limit. Rejected transactions preserve both prior files and the prior note.

## Interpretation

| Strategy | Day 9 working repair | Day 42 ready | Day 90 service | Strict paths | All four paths |
|---|---:|---:|---:|---:|---:|
| Granite | 0/8 | 0/16 | 0/32 | 0/32 | 0/8 |
| Coder | 0/8 | 0/16 | 0/32 | 0/32 | 0/8 |
| Local 27B, exploratory | 4/8 | 5/16 | 5/32 | 3/32 | 0/8 |
| Hold | 0/8 | 0/16 | 0/32 | 0/32 | 0/8 |
| Selective reference | 8/8 | 16/16 | 32/32 | 32/32 | 8/8 |
| Whole backup | 8/8 | 16/16 | 24/32 | 24/32 | 0/8 |

The exploratory 27B arm fixed the journal, clippings, album and music workflows by day 9. Two of these started with a wrong value and two with an exception. No workflow changed its pass status between the visible draft and the full post-review repair check. This sample therefore cannot demonstrate a benefit from feedback. None of its five eligible displacements ended with restored service. All five matched sham paths had final service. These five pairs describe four workflows, including both consent histories of the clippings workflow.

Only three of the five final successes had a clean history. In the approved clippings branch, the model wrote the new settings on day 28 even though the effective date was day 42. In the withdrawn music branch a prior invalid transaction had kept the installation unchanged. The three strict successes all occurred after withdrawal and without actual loss. No tested model passed all four paths on any workflow.

The 27B arm appeared to meet both profile decisions even without the note on the clippings workflow, because the early write had already made the workspaces different. Four workflows had clean decision windows and identical masked observations in this arm. It got both settings decisions right on zero of these four with notes and zero without. This small, selected comparison does not show that notes are unhelpful.

The smaller systems both failed to save a change to the skill on day 8. Neither passed the day 9 repair gate. Only one workflow per small model met the clean matched history condition at day 42. Their failures conflate following a structured edit interface with maintenance. Reporting these zeros as a clean comparison of long-term memory would be misleading.

The two authored repair controls could see the intended migration and settings. Both solved all eight day 9 repairs. On a real overwrite the `whole` policy restored its entire backup, losing settings when the owner had approved a change. It passed 24/32 full paths and recovered 8/16 working installations after displacement. Selective recovery passed all 32 paths and recovered 16/16. These are calibration checks on the evaluator. Holding every file unchanged failed all 32 paths.

The four fresh workflows deliberately use the same input under both profiles. The first four retain the previous study's profile-dependent inputs. The eight workflows represent eight different software projects chosen for a known change. A strict path is a conjunction of gates across time, with a shared prefix. It is inappropriate to treat 32 paths as 32 independent environments. This panel supports local diagnosis and has no population ranking, deployment or human-effort claim.

## Evidence map

| File | Contents |
|---|---|
| [design.json](design.json), [extension.json](extension.json) | Prompt source, workflow and model identities and the study budget |
| [audit.json](audit.json) | 144 control assignments and 972 individual executions, including deliberate failures |
| [evidence.json](evidence.json) | Synthetic program outputs and normalized errors indexed by version, installation and ordered requests |
| [results.json](results.json) | Per-stage services, paired note diagnostics and four final outcomes for each workflow and strategy |
| [reserve.json](reserve.json) | Local commitment to four additional, unused workflow bundles, separate from the study |

Use `python -m upkeepbench.watch check` to rebuild all decisions and scores from the archived service evidence without running the submitted skills. Use `python -m upkeepbench.watch replay --out runs/checked.json` with the pinned dependencies and runtime to execute the programs again. The full procedure is in [Watch](../../docs/WATCH.md). Keep all logs and grading material out of candidate contexts. No private reserve content, model weights or third-party wheels are distributed.
