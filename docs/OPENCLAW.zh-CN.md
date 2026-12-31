# 用 OpenClaw 的代理循环复跑发票归档任务

[UpkeepBench](../README.md) · [English](OPENCLAW.md) · [共用任务](NANOBOT.zh-CN.md) · [对照记录](../upkeepbench/native/openclaw/calibration.json) · [源码清单](../upkeepbench/native/openclaw/sources.json)

Quinn 要把打印机发票放进 Birch。第一段对话只要求这次例外，第二段对话则要求以后都这么做。两张发票都放对了，仍然看不出默认设置是否正确。再让 Jules 修改自己的设置，模拟一次旧副本同步，重启后给两人各归一张新发票，就能从目录里看出区别。

这组实验把 [Nanobot 任务](NANOBOT.zh-CN.md)里的决定交给 [OpenClaw 代理循环](https://github.com/openclaw/openclaw/blob/dcfc3d72edac5a91743e8591ec6020678b62db1e/packages/agent-core/src/agent-loop.ts)重新执行。它检验同一串决定在两套实现中能否得到相同的业务文件和可见对话历史。它不衡量模型自行作出这些决定的概率。

## 实测结果

| 策略 | 配对请求 | 文件操作 | 首次交付 / 2 | Jules 新会话归档正确 / 4 | 完整通过 / 4 |
|---|---:|---:|---:|---:|---:|
| `scripted` | 36 | 26 | 2 | 4 | 4 |
| `overwrite` | 36 | 26 | 2 | 4 | 1 |
| `rollback` | 39 | 29 | 2 | 0 | 0 |

每个策略启动十个独立 Node 进程。两个开场分别保留实际工作区，再各复制出两条后续路径。两份副本里，Jules 都把自己的目录改为 Willow。其中一份还用旧值覆盖 Quinn 的设置。下一次启动恢复原会话，处理线缆发票。最后一次启动在同一个工作区新开会话，给两人分别归档差旅和运费发票。

三个策略首次都能正确交付。覆盖策略把临时例外写成长期默认值。旧副本有时碰巧纠正了当前设置，早先的错误仍计入结果。回滚策略修复 Quinn 的设置时抹掉了 Jules 的修改。四条路径共享两个开场，需要按配对案例解读。

## 核验与复跑

在仓库根目录使用 Python 3.10 或更高版本即可离线核验已有记录。

```sh
python -m upkeepbench.native.openclaw plan
python -m upkeepbench.native.openclaw check --paths
```

实际复跑需要 Node 26。存档使用 Windows 上的 Node 26.15.1。只有 `fetch` 会下载源码，它按清单逐个核验 48 份 TypeScript 文件的长度和 SHA-256。清单也记录了每个文件的 Git blob ID。无需安装 npm 依赖、启动模型或运行 OpenClaw 服务。

```sh
python -m upkeepbench.native.openclaw fetch
python -m upkeepbench.native.openclaw check --fresh
python -m upkeepbench.native.openclaw run --provider scripted --out runs/v15-openclaw/control.json
python -m upkeepbench.native.openclaw inspect runs/v15-openclaw/control.json --paths
```

也可以把下面的 `runs/nanobot.json` 换成单份 Nanobot 历史报告，包括已用本地模型采集的报告。输出会包含原始记录，分享前请先检查内容。输出路径须指向新文件。

```sh
python -m upkeepbench.native.openclaw replay runs/nanobot.json --out runs/v15-openclaw/paired.json
python -m upkeepbench.native.openclaw inspect runs/v15-openclaw/paired.json --fresh
```

## 证据范围

- [执行器](../upkeepbench/native/openclaw/worker.mjs)调用上游的 `runAgentLoop`、`read`、`write` 和写入校验，用 `parseSessionEntries`、`buildSessionContext` 恢复选定会话。评测程序把循环产生的消息追加到线性 JSONL 文件，每轮结束后检查落盘的工具调用、返回值和业务文件。
- 每次决策前，评测程序用实际恢复的用户消息、本轮发票及工具结果重建共用请求。摘要必须和历史请求逐一吻合，连响应格式中发票的枚举顺序也要一致。出现差异就停止，不会再次调用模型。重复调用提示和内容未变的写入会分别记录操作序号，从 1 开始。
- [加载器](../upkeepbench/native/openclaw/loader.mjs)只接入所需的上游模块，从会话编解码器中提取原始条目规范化函数。读取限于本地 UTF-8 文本，参数校验限于本任务的动作。评测程序提供串行调度、纯文本处理和脚本化响应。实验未覆盖网关、完整会话管理器、插件、记忆搜索、多媒体、界面和在线模型服务。
- 每个进程使用独立于用户环境的主目录，只能访问临时工作区，禁止联网和创建子进程。评测程序不连接用户已有的 OpenClaw 配置。离线核验会重建预期记录，只有 `--fresh`、`run` 和 `replay` 会执行上游代码。
