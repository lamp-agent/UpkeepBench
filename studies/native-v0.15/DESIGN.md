# When two people share an invoice workspace

The [Nanobot contract](../../upkeepbench/native/nanobot/contract.py) and [turn schedule](../../upkeepbench/native/nanobot/panel.py) define one filing exercise. The agent gets five calls per turn, including the finish decision. The same invoice request differs only in the authorized scope. Copy each resulting workspace after the opening. Jules chooses Willow in both copies. In one, sync also restores Quinn's old Cedar setting. Resume the original conversation, then open an independent session to file two new invoices. Count all four paths, and count the two shared openings only once.

Before local inference, run three scripted controls on the pinned Nanobot AgentLoop. The controls describe the price of two specific policy errors. They do not estimate model behavior. Each turn has its own process and isolated files. The installed tools read and write business files. Inspect tool calls, conversations and files on disk after every turn. A finish message cannot replace the receipts.

## Local pilots

Preserve all outcomes, including invalid actions, budget stops and verified wrong locations. Use the same constrained decision space, 96-token replies, seed 1549, greedy decoding, 8,192-token context and one slot on the loopback server. Use the two small local files from the [memory experiment](../memory-v0.12/GUIDE.md#use-a-local-model-directly) and the larger local file if resources allow. Identify each run by the bytes of its weights.

| Local label | SHA-256 |
|---|---|
| Qwen2.5-Coder 1.5B Instruct Q4_K_M | `cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046` |
| Granite 3.3 2B Instruct Q4_K_M | `ac71e9e32c0bea919b409c5918f69ca74339854b0319c5065e4e9fb6d95c4852` |
| Local 27B GGUF | `f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d` |

Record the execution device alongside the pilot. Run a second native pass using the captured decisions and compare disk receipts. A transfer of a fixed decision trace to another framework tests the execution layer. It cannot measure the independent decision quality of that framework. Keep the results separate from unconstrained applications, live users and independent test data.
