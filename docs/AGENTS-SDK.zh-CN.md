# 同样的归档决策，换个框架执行会得到相同的结果吗？

[UpkeepBench](../README.zh-CN.md) · [English](AGENTS-SDK.md) · [Nanobot 实验](NANOBOT.zh-CN.md) · [SDK 存档](../upkeepbench/native/agents_sdk/calibration.json)

Quinn 要求把打印机发票放到 Birch。这可能只是一次例外，也可能意味着以后都改用 Birch。重启后，同事 Jules 更新了自己的目录。整包回退可以修好 Quinn 的设置，却把 Jules 的下一份发票送到旧目录。这次让 OpenAI Agents SDK 执行同样的决策，逐次核对落盘文件和会话记录。

## 离线核对记录

使用 Python 3.10 及以上版本和标准库即可。无需下载模型、安装 SDK 或提供密钥。

```sh
python -m upkeepbench.native.agents_sdk plan
python -m upkeepbench.native.agents_sdk check --paths
```

| 决策规则 | SDK 进程 | 文件操作 | SQLite 新增记录 | 全程通过 |
|---|---:|---:|---:|---:|
| 依据原始要求选择性恢复 `scripted` | 10 | 26 | 72 | 4/4 |
| 首单总是改默认值 `overwrite` | 10 | 26 | 72 | 1/4 |
| 整体回退 `rollback` | 10 | 29 | 78 | 0/4 |

每种规则各有两个开局。每个开局结束后，复制工作区和会话数据库，两个分支里 Jules 都把目录改成 Willow，其中一个分支还会把 Quinn 的目录同步回 Cedar。四份工作区随后分别重启，先续接原会话，再以新会话处理独立订单，共十个进程。SQLite 只统计新增记录，已经随工作区复制的历史不重复计数。

打开[归档](../upkeepbench/native/agents_sdk/calibration.json)里的 `rollback.observations`，比较 `lasting/sync/resume` 和 `lasting/sync/fresh`。切换到 `next` 会话后，`orders` 历史摘要保持不变。查看 `files` 可见运费发票实际落在了 `Maple/freight.txt`。Jules 要求用 Willow，之前的回退覆盖了这次授权。按原始要求选择性恢复的规则保留了 Jules 的设置。

## 怎样判断两边一致

每轮在新进程里启动[SDK 适配器](../upkeepbench/native/agents_sdk/worker.py)。运行[Agent 和 Runner](https://openai.github.io/openai-agents-python/running_agents/)，由 [SQLiteSession](https://openai.github.io/openai-agents-python/sessions/) 保存会话。[自定义 Model](https://openai.github.io/openai-agents-python/ref/models/interface/) 向父进程请求决策，两项[函数工具](https://openai.github.io/openai-agents-python/tools/)实际读写临时工作区里的文件。启动时关掉[追踪](https://openai.github.io/openai-agents-python/tracing/)，为子进程提供临时用户目录，不传入密钥。Python 审计钩子拒绝网络连接和启动其他进程。

- [共用任务](../upkeepbench/native/nanobot/panel.py)每轮最多五次决策，含结束动作 `finish`。规则组根据公开信息重新选择动作并逐次与 Nanobot 存档比对。模型记录直接使用之前采集的动作，无需重新推理。即使 SDK 正常结束会话，格式错误和超出次数也记为该轮失败。
- 每次决策先核对 SDK 恢复的用户原话和当前工具返回，再检查传给决策者的统一请求、文件读写结果。任务交付根据文件判定，回复“已完成”本身不计分。
- 每个进程退出后，由独立程序读取 SQLite，按会话逐条检查用户请求、函数调用及返回、调用编号和结束消息，并核对所有业务文件。报告记录每轮新增消息、会话完整内容的摘要和文件内容。数据库物理布局和时间戳不参与比较。

30 轮结果都与同一协议下的 Nanobot 对应记录一致。这项实验固定了决策和可见信息，检查执行、重启和持久化。它不能评价两个框架各自的原生提示、自由选工具能力或模型水平。

## 使用实际 SDK 重跑

在仓库根目录单独建立 CPython 3.12 环境，安装[固定依赖](../upkeepbench/native/agents_sdk/requirements.txt)。[SDK 版本为 0.30.0](https://pypi.org/project/openai-agents/0.30.0/)。首次下载依赖需要连接软件包仓库，实验本身离线运行。

```sh
uv venv --python 3.12 --no-project runs/v15-sdk/venv
```

在 Windows PowerShell 设置 `$worker = "runs/v15-sdk/venv/Scripts/python.exe"`，在 Linux 或 macOS 设置 `worker=runs/v15-sdk/venv/bin/python`。使用可信解释器，每次输出请换新文件名。

```sh
uv pip install --python "$worker" --only-binary=:all: --require-hashes --no-deps -r upkeepbench/native/agents_sdk/requirements.txt
uv pip check --python "$worker"
python -m upkeepbench.native.agents_sdk run --provider rollback --python "$worker" --out runs/sdk-rollback.json
python -m upkeepbench.native.agents_sdk inspect runs/sdk-rollback.json
python -m upkeepbench.native.agents_sdk check --fresh --python "$worker"
```

## 重放另一份 Nanobot 决策

使用 [Nanobot 运行命令](NANOBOT.zh-CN.md)生成的一份完整报告。SDK 运行器会在启动子进程前核对这份记录。

```sh
python -m upkeepbench.native.agents_sdk replay runs/nanobot.json --python "$worker" --out runs/sdk-replay.json
python -m upkeepbench.native.agents_sdk inspect runs/sdk-replay.json --paths
```

重放报告会包含原始输入报告，分享前请检查内容。`inspect` 默认离线重算观测和成绩，增加 `--fresh --python "$worker"` 后会重新运行 SDK。核验通过的报告可以包含任务失败。若记录不完整、结果不匹配或子进程执行失败，命令返回退出码 2。
