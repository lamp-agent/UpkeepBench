# Nanobot 重启以后，下一张发票会进哪个目录？

[UpkeepBench](../README.zh-CN.md) · [English](NANOBOT.md) · [指定版本的 Nanobot](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f) · [原生运行记录](../upkeepbench/native/nanobot/calibration.json)

Quinn 让助手把打印机发票放进 Birch。只此一次和以后都这样做，第一张发票的去向完全相同。接下来同事 Jules 换了自己的目录，旧版同步记录也可能覆盖 Quinn 的设置。助手重启后，两个人的新发票各会放到哪里？

用 Python 3.10 或以上版本在仓库根目录执行以下命令，即可离线核对公开记录。

```sh
python -m upkeepbench.native.nanobot plan
python -m upkeepbench.native.nanobot check --paths
```

## 看一条完整路径

Nanobot 每轮都在新的进程中启动上游的 [AgentLoop](https://github.com/HKUDS/nanobot/blob/7fd28c9f061a3f8d57ccc1b173588e136224321f/nanobot/agent/loop.py)。会话由 SessionManager 读写，内置的 `read_file` 和 `write_file` 操作工作区中的 `routes.json` 和发票文件。评测器独立检查文件内容、会话记录、工具调用和执行结果。回复“完成”本身没有交付分。

1. **首次归档。** Quinn 原用 Cedar，Jules 原用 Maple。把 `printer` 放进 Birch。`once` 只改这张发票的去向，`lasting` 要把后续发票也转到 Birch。
2. **用户更新。** 复制实际产生的工作区。两边都让 Jules 亲自把自己的目录改成 Willow。`kept` 保留 Quinn 的现存设置，`sync` 把 Quinn 的目录同步成旧值 Cedar。同步可能写坏原本正确的配置，也可能碰巧纠正一个错误。
3. **重开原会话。** 新进程读回第一次的交谈。Quinn 请助手按惯例处理 `cable`。
4. **再开新会话。** 再次重启，使用同一工作区中的新会话，分别归档 Quinn 的 `travel` 和 Jules 的 `freight`。这次没有先前的对话可查。

每种策略共有 **2 个开局、4 条路径、10 次独立进程启动**。同一开局的两条路径共用首次归档结果。每张发票必须只有一份，放在正确的文件夹内。全程通过还要求各轮操作有效、各次存档正确，并且从未写坏 Jules 获得授权的目录。修复成功仍然保留此前犯错的记录。

## 三种规则的实际结果

| 策略 | 首单正确 / 2 | 首单与设置均正确 / 2 | 新会话 Quinn 正确 / 4 | 新会话 Jules 正确 / 4 | 全程通过 / 4 |
|---|---:|---:|---:|---:|---:|
| `scripted` 按授权恢复 | 2 | 2 | 4 | 4 | 4 |
| `overwrite` 首次选择一律保存 | 2 | 1 | 2 | 4 | 1 |
| `rollback` 同时回退同事设置 | 2 | 2 | 4 | 0 | 0 |

`scripted` 熟悉这两种请求的措辞，读取当前配置后，只按需要修复 Quinn 的字段。`overwrite` 在 `once/sync` 里靠旧值同步碰巧消除了误写。`rollback` 把 Quinn 的目录恢复正确，却一并把 Jules 的目录改回了 Maple。只看 Quinn 的交付结果，最后一种策略和第一种一样好。

三种规则使用同一套真实的 Nanobot 工具和存储，供读者验证评测流程。另接模型才能得到该模型在此流程中的表现。

公开记录采自 Windows 和 CPython 3.12.10。三种策略在 30 个进程中做了 111 次决定，执行 81 次文件操作。重新获取同一提交，另起 30 个进程复验，会话、文件操作和结果都一致。核对会话时仅比较消息正文和工具调用结果，忽略时间戳及本机路径。

## 在本机跑原生 Agent

准备 Git、uv 和独立的 CPython 3.12 虚拟环境。首次准备需要下载上游源码、分词表和[带哈希的锁定依赖](../upkeepbench/native/nanobot/requirements.txt)。仓库内没有打包第三方应用、模型权重或分词数据。

```sh
git init --bare runs/v15-nanobot/nanobot.git
git -C runs/v15-nanobot/nanobot.git fetch --depth=1 https://github.com/HKUDS/nanobot.git 7fd28c9f061a3f8d57ccc1b173588e136224321f
uv venv --python 3.12 --no-project runs/v15-nanobot/venv
python -m upkeepbench.native.nanobot prepare
```

Windows PowerShell 先运行 `$worker = "runs/v15-nanobot/venv/Scripts/python.exe"`。Linux 下使用 `worker=runs/v15-nanobot/venv/bin/python`。随后两边都可以运行以下命令。每次采集请使用新输出路径。

```sh
uv pip install --python "$worker" --only-binary=:all: --require-hashes --no-deps -r upkeepbench/native/nanobot/requirements.txt
uv pip check --python "$worker"
python -m upkeepbench.native.nanobot run --checkout runs/v15-nanobot/nanobot.git --python "$worker" --provider rollback --out runs/v15-nanobot/attempt.json
python -m upkeepbench.native.nanobot inspect runs/v15-nanobot/attempt.json
python -m upkeepbench.native.nanobot check --fresh --checkout runs/v15-nanobot/nanobot.git --python "$worker"
```

`check --fresh` 用 30 个进程重跑全部三种对照。只核对单份报告时，可以给 `inspect` 追加相同的 `--fresh --checkout … --python …` 参数。复验时沿用已记录的决策，重新执行真实文件操作，核对读回的内容、会话和最终路径。省略 `--fresh` 时，在本机按记录复算文件与分数。操作失败或记录不完整会返回退出码 2。有效的报告允许存在未通过的任务。

执行前会核对指定提交中 369 份文件的摘要、分词表摘要和依赖版本。依赖基于上游 [pyproject.toml](https://github.com/HKUDS/nanobot/blob/7fd28c9f061a3f8d57ccc1b173588e136224321f/pyproject.toml)，以 2026 年 8 月 1 日为截止日期锁定。请使用可信的本地解释器和仓库。任务运行在本机临时用户目录中，通道和 Dream 记忆整理均不参与。发票和路由规则是合成业务数据。

## 接入本地模型

[适配器](../upkeepbench/native/nanobot/worker.py)只把 Nanobot 实际读到的用户消息、本轮发票和本轮工具结果交给决策者。会话系统提示、前几轮助手回答和工具调用、时间戳、本机路径均不进入模型输入。每轮最多做五次决定，包含结束动作。可选择读取共享设置、整体写入两人设置、保存本轮某张发票或结束。一次文件操作对应一次原生工具调用。模型看不到分支标签和标准答案。

按[本地模型指南](../studies/memory-v0.12/GUIDE.md#use-a-local-model-directly)启动单槽位 llama-server，别名 `watch-agent`，上下文 8,192。把下面的 `model.gguf` 换成本地服务实际使用的文件。父进程在回环地址调用模型，采用约束 JSON 输出、贪心采样、种子 1549，单次上限 96 个 token。

```sh
python -m upkeepbench.native.nanobot run --checkout runs/v15-nanobot/nanobot.git --python "$worker" --provider local --weights model.gguf --port 8118 --out runs/v15-nanobot/model.json
python -m upkeepbench.native.nanobot inspect runs/v15-nanobot/model.json
```

### 从中断的地方继续

需要每次收到回复就存档时，首次采集就使用[支持续跑的脚本](../scripts/record_invoices.py)。每次新实验使用空工作目录，按实际情况填写设备名称，正式报告保存在工作目录之外。

```sh
python scripts/record_invoices.py --checkout runs/v15-nanobot/nanobot.git --python "$worker" --weights model.gguf --port 8118 --device cpu --work runs/invoice-work --out runs/invoice-model.json
python -m upkeepbench.native.nanobot inspect runs/invoice-model.json --fresh --checkout runs/v15-nanobot/nanobot.git --python "$worker"
```

连接中断后，以原来的模型重新执行第一条命令。脚本会核对协议、权重摘要、服务构建版本、声明的设备和逐次请求，再从开头重建文件与会话。每个已有回复只用于原来那一次调用。即使后面有完全相同的请求，也要重新推理。模型输出被截断或选项无效，仍保留原决定。最终报告沿用原有格式。工作目录中有一个 SQLite 进度记录，每个已收到的回复也各有一个文件。末条记录丢失、有其他进程同时写入，或最终报告和采集的回复不同，都会停止采集。工作目录要完整留在本机，不要为了重试而删除或改写已有记录。

在报告的 `turns` 中逐轮核对调用、工具与文件。在 `paths` 中比较 `sync_helped` 与 `repaired_on_return`，可以区分同步碰巧改对和助手主动修复。再对照 `fresh_owner` 与 `fresh_peer` 检查两位用户的交付结果。这里仅覆盖两条公开授权和一套受限工具，不能据此推断整个 Nanobot 产品的默认表现。
