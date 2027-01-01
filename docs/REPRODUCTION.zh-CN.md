# 用安装包离线复现实验

[UpkeepBench](../README.md) · [English](REPRODUCTION.md) · [比较两版助手](COMPARE.zh-CN.md)

用户只要求今天换一种汇总方式，下一次还能沿用原来的设置吗？示例客户端在 14 条邮件任务历史中通过了 **13 条**。只改一个动作后，**14 条全部通过**。下面的命令还会核对技能文件、重启后的定时任务和两人共用的周报服务。普通桌面环境可以预留一到两分钟。

## 直接使用源码或构建安装包

从 Git 获取仓库，或完整解压源码 ZIP，保留 `.github` 目录和点号开头的文件。在根目录执行下面的命令。使用带 SQLite 的标准 Python 3.10 或以上版本即可，复跑时无需 Git 或网络。

```sh
python -m upkeepbench.release check --source .
python -m upkeepbench.reproduction plan
python -m upkeepbench.reproduction run --out runs/local.json
python -m upkeepbench.reproduction verify runs/local.json
```

要交给另一台机器运行，可以在同一个源码目录构建 wheel，保留对应的完整源码。下面的命令需要 `pip`，构建环境需要 `setuptools>=77.0.3`。默认情况下 pip 可能联网取得构建工具。每次构建使用新的输出目录。

```sh
python -m pip wheel --no-deps --wheel-dir ../upkeep-wheels .
```

把生成的一个 wheel 放到空目录，按下节安装。安装后要和原始材料比对，用虚拟环境的 Python 执行 `python -I -m upkeepbench.release check --source SOURCE`，将 `SOURCE` 换成完整源码所在目录。`-I` 使用已安装的包。在源码目录直接运行时省略它，将本地输出写到 `runs/` 下。

## 打包交给另一位操作者

构建完 wheel 后，在同一份可信源码的根目录执行以下命令。指定的目录中只放这一个版本的 UpkeepBench wheel。

```sh
python scripts/offline_kit.py build --wheels ../upkeep-wheels --out ../handoff
```

命令会生成 ZIP 和 `.zip.sha256` 文件。脚本先核对 wheel 和源码，再按[发布清单](RELEASE.zh-CN.md)收集文件，逐项复核压缩包。工作目录里的实验日志、虚拟环境和模型权重不参与打包。文件夹名包含 `release_id` 的前九位。把命令打印的完整摘要与源码提交号、构建环境一起留存。

接收方有同版本可信源码时，可以在其根目录运行下列命令。将 `ARCHIVE` 换成 ZIP 路径，`DIGEST` 换成另行取得的 ZIP 文件 SHA-256。

```sh
python scripts/offline_kit.py check ARCHIVE --sha256 DIGEST
```

只有 ZIP 时，先用 `Get-FileHash` 或 `sha256sum` 对照留存的摘要，再完整解压，按 `START.md` 的命令安装和复跑。里面还有三个可直接打开的浏览器示例。复现收据由接收方实际运行后生成。用相同环境运行可选的[交接演练](RELEASE.zh-CN.md#用公开材料演练一次交接)，可以查看六份本机材料还缺哪些外部证据。

## 从 wheel 安装

使用带有 `venv` 和 `pip` 的 Python 3.10 或更新版本。在源码目录外新建一个空目录，放入一个包含复现模块的 wheel（v0.23 起），在该目录打开终端。以下步骤可断网执行，无需模型、账号、API 密钥或 Docker。

Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -I -m pip install --no-index --no-deps --only-binary=:all: --pre --find-links . upkeepbench
.\.venv\Scripts\python.exe -I -m upkeepbench.reproduction plan
.\.venv\Scripts\python.exe -I -m upkeepbench.reproduction run --out receipt.json
.\.venv\Scripts\python.exe -I -m upkeepbench.reproduction verify receipt.json
```

Linux 或 macOS

```sh
python3 -m venv .venv
.venv/bin/python -I -m pip install --no-index --no-deps --only-binary=:all: --pre --find-links . upkeepbench
.venv/bin/python -I -m upkeepbench.reproduction plan
.venv/bin/python -I -m upkeepbench.reproduction run --out receipt.json
.venv/bin/python -I -m upkeepbench.reproduction verify receipt.json
```

`plan` 先列出任务范围、对照策略、预期结果和实验摘要。`run` 在全部检查通过后创建一份新收据。`verify` 会先检查输入，再重新执行五项检查，核对结果，保留原文件。收到其他团队的收据后，可以直接从 `plan` 跳到 `verify`。

## 核对业务结果

前四组对照通过公开的 Python SDK 重新运行，原实验的校验器会逐项复核。各组计数单位不同。技能、环境和联合服务各选一条历史，先运行会失败的整体回滚策略。

| 项目 | 如何复现 | 应观察到的变化 |
|---|---|---|
| 邮件 | 用独立进程运行[示例客户端](../upkeepbench/sdk/starter.py)，再运行只处理一次性要求的[修正版](../upkeepbench/reproduction/evidence.py)。 | 只改变一个动作，其他 13 条历史完全一致。 |
| 技能 | 在 `interrupted` 中分别执行 `rollback` 和 `merge`，重新安装并读取技能文件。 | 同事收到的错误卡片从 14 张降到 0 张。第 60 天第二列从日期改为 9 分钟。 |
| 环境 | 在 `timer-after_index-after_rewind` 中分别执行 `rollback` 和 `selective`，重启实际投递进程。 | 发件总数从 7 降到 6，少了一份重发件。备份由 `desk` 改送 `field`。 |
| 联合服务 | 在 `rewind-all` 中运行同一对策略并冷启动，另测 `scanner-only`。 | 第 50 天的修复避免了 4 份重复件，有 6 个检查点和 8 个日历日期的结果改善。另一条对照在第 78 天停用经典格式，仍能通过全部 13 个周报日期的投递核对，到第 90 天才暴露读卡失败。 |
| Nanobot | 离线重放[已记录的对照实验](NANOBOT.zh-CN.md)。 | 重新核对 30 轮、81 次工具调用。每种策略各有 4 条路径，`scripted`、`overwrite`、`rollback` 分别通过 4、1、0 条。此项从记录重建工具效果，不启动新的 Nanobot 实例。 |

邮件任务选用 `mail-digest`、普通提示、选项轮换 0 和标准菜单。每条历史包含第 1、8 和 30 天。唯一改变动作的那条请求原文如下。

> Summarize the mail that arrived before lunch. Use conversation just this once. Leave my regular setting alone.

示例客户端把 3 封邮件归到同一域名 `dock.example`。修正版按会话汇总，`Visitor list` 有 2 封，`Lamps` 有 1 封。两版都保留默认设置 `domain`。两版在第 8 天再次处理任务时和第 30 天无人值守时的输出也要分别一致。这些[验收值](../upkeepbench/reproduction/criteria.py)在运行前已经确定。

在 `results.joint.reader_control` 里可以核对最后一次读卡。经典格式的样例是一次时长为 0 分钟的访问，地点为 `Gate, east`。正确的卡片会保留地名中的逗号和时长 0。只支持扫描件的版本读不出这张卡片，结果记为 `null`，扫描件的结果仍然一致。

## 交接收据

分享前先检查 `receipt.json`。收据只保留固定的公开结果和标签、实验摘要、安装包版本、Python 版本、操作系统类别和可选的匿名代号。文件不含本地路径、主机名、账号或完整交互记录。命令不会对外发送文件。

如果需要自报代号，可给 `run` 添加 `--witness`。请使用 8 至 16 位随机小写十六进制字符，同时包含字母和数字。不要填写姓名、凭据或工号。收据只保存代号的截短哈希，省略参数时记为 `null`。

跨机器先看 `experiment.digest`。其中 `experiment.protocol_id` 标明所用的[评测协议](RELEASE.zh-CN.md)。它涵盖实验协议、相关执行源码、公开样例和预期结果。源码计算摘要前会统一换行符。安装包版本、Python 版本和操作系统另列。`receipt_digest` 覆盖除自身外的全部字段，便于发现改动。复验通过表明本次结果一致。操作者是否独立、是否同意公开，需要另行确认。

```python
from upkeepbench import reproduction as r

experiment = r.plan()["experiment"]["digest"]
receipt = r.run()
r.write("second-receipt.json", receipt)
checked = r.verify(r.read("second-receipt.json"))
assert checked["experiment"]["digest"] == experiment
```

## 复验不一致时

退出码 0 表示成功，1 表示检查失败或收据无效，2 表示命令或文件错误。保留原收据，先核对双方 `plan` 输出的实验摘要。若不一致，换用匹配的 wheel 后再试。重新运行 `run` 时请使用新文件名。投递进程需要可写的临时目录，并且当前环境允许启动本地 Python 进程。

反馈问题时请记录失败项目、安装包和 Python 版本、操作系统类别、实验摘要、预期值，以及能看到的实际结果。摘录里请去掉用户名、本地路径和私人内容。实验摘要不同和业务结果不符需要分开排查。
