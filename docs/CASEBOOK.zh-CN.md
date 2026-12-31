# 维护案例来自哪里

[English](CASEBOOK.md) · [15 个上游修复事件](../studies/casebook/README.md) · [机器可读清册](../studies/casebook/index.json)

我们从 6 个项目的公开变更记录中选出 15 个修复事件，用专门编写的小型输入复现了修复前后的差异。这些证据说明组件在特定条件下做了什么。真实用户委托助手执行维护后，工作是否恢复，现有记录还无法回答。

## 从一个结果查回原始记录

在仓库根目录使用 Python 3.10 或更高版本运行。审核只读本地公开记录，无需安装额外依赖、下载上游项目、启动服务或调用模型。

```sh
python -m upkeepbench.casebook audit
python -m upkeepbench.casebook show mem0-reset
python -m upkeepbench.casebook export --out runs/casebook.json
python -m upkeepbench.casebook audit --index runs/casebook.json
```

`show` 也接受 `sheets`、`books` 等名称。`export` 只新建文件。`audit` 检查清册摘要，再从仓库记录重建清册并逐项比较，发现差异时返回非零退出码。重新执行上游软件、核实第三方许可需要各自的证据。

以 `component_changes.mem0-reset.conditions.same-manager` 为例。`specification` 指向[案例定义](../upkeepbench/incidents/cases/mem0-reset.json)，`observations` 指向[修复前后的两次观察](../studies/incidents-v0.12/ledger.json)，`snapshot` 指向[后续版本的观察](../studies/incidents-v0.12/snapshot.json)。路径中 `#` 后的部分使用 JSON Pointer。数组从 0 开始计数，键名中的斜杠写成 `~1`。

Mem0 在后续版本中重置历史后，复用同一个管理器写入会失败，重新打开则成功。查阅[后续变更](https://github.com/mem0ai/mem0/pull/5541)和[实际调用方](https://github.com/mem0ai/mem0/blob/01e71093f862b7a76d83384433f7be3a955da06e/mem0/memory/main.py#L2155-L2157)可以看到，调用方已改为替换管理器。清册保留了原探针观察到的旧症状。公开客户端是否也会丢失写入，仍留空。

## 同一修复只算一次

| 证据 | 计数单位 | 观察范围 |
| --- | --- | --- |
| [历史复现](../studies/incidents-v0.12/README.md) | 6 个项目的 15 个修复提交 | 17 个故障输入、24 个对照输入，修复前后各观察一次，得到 82 条成对记录。 |
| [2026 年 12 月 26 日的版本快照](../upkeepbench/incidents/adapters/snapshot.json) | 同一批 41 个输入 | 4 个事件直接运行，8 个需要适配，3 个未完成。按输入计，30 个符合预期，1 个重现旧症状，10 个缺少观察。 |
| [OpenClaw 补验](../studies/fieldchecks/openclaw/observations.json) | 补齐 7 个输入 | 核对搜索命中和同步计划中可以直接比较的字段。安排了同步，不能据此认定删除已经完成。 |
| [Hermes 补验](../studies/fieldchecks/hermes/observations.json) | 补齐其余 3 个，复查 5 个 | 在新进程里重读已保存的定时任务，并在重启后重复检查技能恢复和同名冲突。 |

现在 41 个输入都有后续组件证据，结论限于各自记录的字段。15 项补验沿用了原有 5 个事件和已固定的版本。原快照的未完成记录仍可查。`memu-skills` 后续版本涉及的文件与原修复版本完全相同。两个 memU 案例的探针都停在拟写入的内容。仅凭项目数量也无法认定样本相互独立。

[历史案例评审准则](../CONTRIBUTING.md#a-historical-regression)要求标明上游链接、完整提交号和文件，两侧使用同一探针，并提供故障输入和相邻的正常对照。作者预先写明健康状态和旧症状涉及的字段。审核将实际保存的值与这些预期逐项比较，包括 JSON 类型。每个事件都注明探针的观察范围和代替实际依赖的部分。

## 哪些实验复用了材料

两份报告中的 576 含义不同。[Variation](../studies/memory-v0.12/variation/) 的双人改写实验每种措辞有 432 个情境。单人改写实验取了 36 批发票和 36 批提醒，每批有 4 组措辞组合，重复 2 次，每个控制器共运行 576 次。[Follow-up](../studies/followup-v0.13/) 取同样的 72 批任务和 4 组措辞组合，分别检查两个人的字段。因此，每个控制器**每轮**有 576 个字段干预。两项研究始终围绕发票和提醒这两种服务。

- **依赖升级。** 清册列出 12 对发行包版本、来源和校验值。[Upgrade](../studies/upgrade-v0.4/) 的 4 对版本在 [Watch](../studies/watch-v0.5/) 中再次使用。Watch 和 [Methods](../studies/methods-v0.6/) 分别有 152、324 条执行证据，其中 128 条相同。[Rounds](../studies/rounds-v0.9/) 在同样 8 个包上记录了 2,336 个请求，[Attention](../studies/attention-v0.10/) 沿用其执行索引。[Relay](../studies/relay-v0.11/) 的另 4 对版本对应 4,178 个请求。两个数字组成的计数数组按版本列出的顺序排列。请求均为编写的任务。
- **格式变更。** [Field](FIELD.zh-CN.md) 的 4 组案例源于 GBFS、EPUB、Jupyter 和 JSON Feed 规范，只模拟其中选定的规则，没有运行上游应用。[Continuity](../studies/continuity-v0.7/) 和 [Dispatch](../studies/dispatch-v0.8/) 使用合成的服务程序，共用其中 8 个。
- **Nanobot。** [Memory](../studies/memory-v0.12/)、[Impact](../studies/memory-v0.12/impact/) 和[原生校准](NANOBOT.zh-CN.md) 都能追溯到 `nano-memory`。Impact 的 4 个版本只有 3 份不同的源文件清单。[Follow-up](../studies/followup-v0.13/) 沿用已有决策，后续操作发生在本地 SQLite 中。
- **存储操作。** [Clarify](../studies/memory-v0.12/clarify/) 记录了 1,705 个操作键。[Variation](../studies/memory-v0.12/variation/) 沿用其中 1,168 个，新增 1,505 个。Cross 复用 Variation 的 1,313 个键，另存了 1,290 个。其中 1 个在更早的 Clarify 中已出现，结果相同。清册的 `also_in_earlier_but_not_parent` 指向这两条记录。三组去重后共 4,499 个键。
- **发票归档。** [共享任务](../studies/native-v0.15/DESIGN.md)的每个对照策略都有 2 个开局和 4 条分支。[OpenClaw](OPENCLAW.zh-CN.md) 和 [OpenAI Agents SDK](AGENTS-SDK.zh-CN.md) 回放 Nanobot 记录的决策。[Hermes](HERMES.zh-CN.md) 自行执行相同的 3 个对照策略，记录的交互和分支与 Nanobot 一致。Hermes 使用历史定时任务修复时的版本，OpenClaw 沿用后续快照的版本。SDK 证据固定了发行包版本，对应的源码提交号留空。4 个运行器共用 1 个任务。
- **本地任务。** [工作环境](../upkeepbench/environment/evidence.py)使用 `nano-restart` 和 `claw-session-sync` 的 8 条历史观察。[技能对照](../upkeepbench/skills/audit.py)引用 Hermes 的 3 个条件，分别查看修复前后。这些关联说明任务如何构造和比较。

## 公开范围及许可

`applies_to_all_entries` 适用于整份清册。这里的材料全部公开，已用于开发，排除在盲测之外。`null` 表示现有资料不足以确认。上游链接和文件摘要本身无法证明独立评审、外部复现、真实用户结果或第三方材料的再分发权。

[Apache-2.0](../LICENSE) 覆盖项目原创软件、文档和合成材料。第三方材料各自适用原有条款。归档的模型回复用于记录实验。贡献前请阅读[许可与来源](STUDIES.md#license-and-provenance)及[案例收集流程](INTAKE.zh-CN.md)。待盲测的材料请留在公开清册之外。
