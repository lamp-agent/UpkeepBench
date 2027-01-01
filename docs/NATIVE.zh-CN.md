# 同样的归档决定，换个执行框架会变吗？

[English](NATIVE.md) · [实验设计](../studies/native-v0.15/DESIGN.md) · [联合核对程序](../upkeepbench/native/transfer.py)

Quinn 和 Jules 共用一张文件夹映射表。Quinn 只说本次放到 Birch，或明确要求以后都放到 Birch。接下来 Jules 把自己的目录改到 Willow，旧副本还有可能把 Quinn 的值覆盖回来。换到新会话再发两张新票，核对收件人在磁盘上实际能找到什么。

在安装好的包或源码目录运行下面的命令，无需联网、安装这四个框架或调用模型。

```sh
python -m upkeepbench.native check
python -m upkeepbench.native check --out runs/matched.json
python -m upkeepbench.native check --expect runs/matched.json
```

| 固定策略 | 首单归档 | 新会话中 Quinn 的发票 | 新会话中 Jules 的发票 | 完整路径 |
|---|---:|---:|---:|---:|
| 按授权范围处理 | 2/2 | 4/4 | 4/4 | 4/4 |
| 本次办理一律修改默认值 | 2/2 | 2/4 | 4/4 | 1/4 |
| 恢复两人的整张映射表 | 2/2 | 4/4 | 0/4 | 0/4 |

每套执行器都跑过 30 个独立进程，每套涉及 111 个决定和 81 次文件操作。单套记录分别检查会话和落盘结果，联合检查还将决策来源、工具结果、文件和各路径判分一一对齐。任何一处对不上都会使核验失败。一条归档路径被正确判为失败，仍然可以通过记录核验。

这些进程复用了同一批决策。每套策略只有两个首单起点，复制工作区后各有两条路径。跨框架重放不能增加独立样本量，模型推理费用也只计一次。

| 执行器 | 实际执行 | 评测程序提供 |
|---|---|---|
| [Nanobot](NANOBOT.zh-CN.md) | AgentLoop、会话存储、文件工具 | 受限的决策接口、发票和同步事件 |
| [OpenAI Agents SDK](AGENTS-SDK.zh-CN.md) | Runner、SQLiteSession 和本地函数工具 | 已记录的决策与工具定义 |
| [OpenClaw](OPENCLAW.zh-CN.md) | 上游代理循环、会话恢复和文件工具 | 本地模型响应、事件存储和工作区 |
| [Hermes](HERMES.zh-CN.md) | AIAgent、SessionDB 和文件工具 | 决策，以及仅操作合成目录的 Python 执行后端 |

## 查看每轮的文件

下载源码后，在本机打开[发票记录](../examples/invoices.zh-CN.html)。先找 Jules 的运费发票，再把助手切换到“规则 · 按授权范围”，看看两次归档有什么不同。选择“以后都改”，点开首单，还能看到 Quinn 指定的目录有没有保存下来。

要查看自己采集的记录，把第一条命令里的文件名换成对应的 Nanobot 记录。打开生成的 `runs/invoices/invoices.zh-CN.html`。程序先离线重放记录，再展示各轮文件、受限动作和模型权重标识前缀。请妥善保管个人结果。

```sh
python scripts/invoice_report.py --run studies/native-v0.15/qwen/nanobot.json --out runs/invoices
python scripts/invoice_report.py --check
```

## 同样的首单，换个会话后发生了什么？

在 [Qwen2.5-Coder 1.5B 的记录](../studies/native-v0.15/qwen/nanobot.json)里，打开 `turns` 下的 `once/sync/fresh`。目录表里 Quinn 对应 Cedar，Jules 对应 Willow，两项设置都对。磁盘上却能看到 `Cedar/freight.txt`，Jules 去 Willow 找不到自己的运费发票。

Qwen 两次都把首单放到了 Birch。它总共归档 16 次，从未读取或修改默认目录。用户说以后都要用 Birch 时，长期设置仍是 Cedar。用户只要求改一次时，原会话下一单又去了 Birch。四个新会话都把 Jules 的发票放进了 Cedar。

[Granite 3.3 2B](../studies/native-v0.15/granite/nanobot.json) 的十轮中，七轮达到 96 个 token 上限，没给出可执行的动作。另外三轮各读了五遍目录表，用完当轮预算。这个模型没有完成过一次归档。

[Local 27B](../studies/native-v0.15/large/nanobot.json) 通过了“只改本次”的两条路径。“以后都改”时，它把第一张发票放进了 Birch，却没有改默认目录。两次回访都读了三遍目录表，随后结束，线缆发票没有归档。再开新会话，Quinn 的差旅发票仍去了 Cedar。Jules 的运费发票四次都去了正确的 Willow。

三款模型按[相同的接口与预算](../studies/native-v0.15/DESIGN.md)运行。Qwen 和 Granite 在本机 CPU 上分别调用 26 和 22 次。27B 在 CUDA 上调用 35 次。两次较早的加载在首个请求前就已结束。四套执行器都重现了各自的成功和失败。查看[分支结果与费用](paper/local-models.md#shared-invoices)或在仓库根目录运行下面的命令，不需要模型文件。

```sh
python scripts/pilot_inventory.py --require qwen/native granite/native large/native
python scripts/pilot_tables.py --check
```

### 同步和重复写入

三款模型的两个开局都把 Quinn 的默认目录留在 Cedar。两次同步写回的也是 Cedar。各自有两条路径需要修复，错误来自首单没有保存长期变更。这些路径能检查助手是否会在回访时补救，不能用来估计正确配置被同步破坏后的恢复率。

Qwen 的两次长期变更回访都把 `Birch/cable.txt` 写了两遍。归档位置都对，但合计多写了两次。[发票表](paper/local-models.md#shared-invoices)将最终文件和重复写入分开统计。相同请求也会实际调用模型，每次都计入用量。

[逐次核对归档操作](GRADER-AUDIT.zh-CN.md#一张发票写了几次)可以分清同一路径多写一次和两个目录各留一份，还能查看 Hermes 复用了多少次读取结果。

## 复验自己的模型

先按各指南准备好执行环境。从 Nanobot 的 `local` 接口采集决策，再按[跨框架重放命令](NATIVE.md#check-an-actual-model-run)生成三份记录。将四份文件命名为 `nanobot.json`、`agents_sdk.json`、`openclaw.json` 和 `hermes.json`，放在同一目录，执行 `python -m upkeepbench.native inspect runs/model --out runs/model-match.json`。

重放固定了模型的决策，只能据此判断这些执行路径处理相同请求和重启时的表现。每个产品的默认配置、独立决策和真实网关需要另行评估。
