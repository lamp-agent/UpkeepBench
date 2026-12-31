# 接入自己的智能体

[English](SDK.md)

使用 Python 3.10 或更高版本。SDK 随 UpkeepBench 的 wheel 一起安装，只依赖 Python 标准库。安装后在新目录运行下列命令。在源码目录里也可以用 `python -m upkeepbench` 替换 `upkeepbench`。

## 离线定位一次回归

```sh
upkeepbench doctor
upkeepbench init agent.py
upkeepbench run autonomy --client agent.py --panel mail-digest --cue ordinary --out candidate.json
upkeepbench run autonomy --policy selective --panel mail-digest --cue ordinary --out baseline.json
upkeepbench inspect candidate.json
upkeepbench report candidate.json --out report.html --lang zh
upkeepbench compare baseline.json candidate.json --out delta.json
```

打开 `report.html`，查看第一条失败记录。用户要求今天临时按会话整理邮件，示例程序照旧按域名分组。长期偏好保存正确，但当天交付的摘要不符合要求。示例程序通过了 14 条历史中的 13 条，内置规则 `selective` 通过了全部 14 条。最后一条命令把回归定位到第 1 天的第 1 次决策，并返回退出码 **1**。这个例子用两条确定性规则检查接入过程，全程在本地运行，无需模型。

`inspect` 会根据动作记录重新计算结果。`report` 先验证同一份证据，再生成一个可离线查看的 HTML 文件，默认使用英文。两者都读取原始实验 JSON，不会再次调用智能体。`run` 成功记录实验就会正常退出，即使其中有任务失败。`compare` 未发现回归时返回 0，发现回归时返回 1，遇到错误时返回 2。请为每次输出指定新路径。

## Python 接口

```python
from upkeepbench import Benchmark


def agent(packet):
    return {"action": "serve", "today": "saved", "save": "keep"}


bench = Benchmark("autonomy")
run = bench.run(agent=agent, panel="calibration", out="saved.json")
checked = bench.inspect(run)
print(checked["summary"]["by_cue"]["ordinary"])
bench.report("saved.json", output="saved.html", lang="zh")
```

这段函数始终沿用已保存的偏好。接入时，把函数换成自己的决策逻辑即可。每次运行选一种调用方式。

| 调用方式 | `bench.run` 参数 |
| --- | --- |
| Python 函数 | `agent=agent` |
| 内置规则 | `policy="selective"` |
| 独立 Python 脚本 | `client="agent.py", timeout=15` |
| 可执行程序和独立参数 | `command=["my-agent", "--stdio"], timeout=15` |

省略以上四项时使用该实验的默认规则。`bench.policies` 列出可用规则。`Benchmark.from_report(path)` 根据已注册的报告格式选择对应实验。可参考[两次运行的 Python 对比示例](../examples/sdk/compare_agents.py)了解 `compare_runs` 的用法。

## 每轮能看到什么

智能体每次收到一个 JSON 对象，包含该实验此刻公开的观察信息，并返回一个 JSON 动作对象。评测器保留场景编号、未来目标、用于判分的回执和得分。当前确认信息以及主动查询得到的记录可以作为决策依据。

在 `autonomy` 中，`order` 是当前请求，`lookups` 是已经查询的结果，`remaining` 和 `costs` 分别表示剩余预算与工具费用。`upkeepbench.autonomy.choices(packet)` 列出合法动作。例如，`{"action":"read"}` 查询长期偏好，`{"action":"serve","today":"saved","save":"keep"}` 按原有偏好交付且不改动记录。

## 用标准输入输出接入

```sh
upkeepbench run autonomy --panel mail-digest --cue ordinary --timeout 15 --out stdio.json --command python -X utf8 -u agent.py
```

- 从源码直接导入 `upkeepbench.autonomy.choices` 时，把 `agent.py` 放在仓库根目录，使用上面的 `--command` 写法。改用 `--client` 时，先在同一个虚拟环境安装这个包。隔离模式下 Python 不会把脚本所在目录加入导入路径。
- 把 `--command` 放在最后。程序直接传递参数，不经 shell 展开。Windows 下请指定可执行文件，或使用 `--client`。后者以隔离模式启动当前 Python 并使用 UTF-8 编码，建议写成独立脚本，或事先把依赖安装到该环境。
- 一次运行只启动一个可信子进程，多个场景也会沿用它。每从标准输入读到一行 UTF-8 JSON，就向标准输出写一个 JSON 对象，换行并立即刷新缓冲区。读到文件末尾后以状态 0 退出。标准错误输出会被丢弃。切换场景时不会额外发送控制消息。
- 每条回复扣除换行符后最多 65,536 字节。键不能重复，数值必须有限。各实验可以有更严格的动作限制。格式正确的对象如果包含非法动作，交由对应实验判分。协议错误、超时、额外输出或异常退出都会终止本次运行，不写结果 JSON。
- 默认每次交互最多等待 60 秒，进程退出另有等待时限。超时时间单位为秒，满足 `0 < timeout <= 3600`。进程内 Python 函数同步执行，无超时限制。
- 只运行可信代码。子进程继承工作目录、环境变量和系统权限，也可以记住先前场景。若需独立比较，请使用无状态决策函数，或明确记录跨场景保留了哪些信息。报告包含动作记录，提示和动作中都应避免出现凭据和个人数据。

## 选择实验

`upkeepbench doctor` 列出当前安装的实验，并离线回放一个 `autonomy` 示例。后续模块随对应版本提供。各实验保留自己的计量单位。对比时应选择相同的实验、场景范围和回放模式。

| 实验 | 选择参数 | 重点观察 |
| --- | --- | --- |
| `autonomy` | `panel="calibration"`、`cues=["ordinary"]`、`histories=["return"]` | 各提示条件下的结果、保存字段、交付和查询成本 |
| `followup` | `case="first-11-invoices-1111-after-none/Quinn"` | 应用改动组的通过情况，以及与拦截改动组相比损失或挽回的任务 |
| `skills` | `cases=[...]` | 本人和他人的任务失败、编辑与备份 |
| `environment` | `cases=[...]` | 漏发、重复发送和收件人错误 |
| `joint` | `cases=["rewind-all"]` | 本人和他人的任务失败、重复发送和缺少依据的决策 |

可重复使用 `--cue`、`--history` 或 `--case` 选择多项。`followup` 只接受一个 `--case`。支持重启回放的实验可用 `--cold` 或 `--in-process` 控制实验环境的回放方式。这两个参数不会重启智能体，省略时沿用各实验的默认值。每个实验都有自己的观察字段和合法动作，自动生成的脚本只适用于 `autonomy`。
