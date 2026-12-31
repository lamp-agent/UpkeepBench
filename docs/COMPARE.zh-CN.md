# 更新 Agent 后，哪些任务变差了？

[UpkeepBench](../README.zh-CN.md) · [English](COMPARE.md) · [接入自己的助手](MEMORY.zh-CN.md) · [比较存储组件的两个提交](IMPACT.zh-CN.md)

两版助手都通过了 **126 次决策中的 60 次**。旧版一直保留原设置，新版会记住每次明确指定的目录。换成新版后，有 38 次从通过变成失败，另有 38 次从失败变成通过。只看首单交付，两版都是 6 次全对。

## 离线重现

在仓库根目录使用 Python 3.10 或以上版本。下面的命令只用标准库。每次导出请用新文件名。

```sh
python -m upkeepbench.memory run --simulate --service invoices --policy hold --out runs/hold.json
python -m upkeepbench.memory run --simulate --service invoices --policy remember --out runs/remember.json
python -m upkeepbench.compare runs/hold.json runs/hold.json
python -m upkeepbench.compare runs/hold.json runs/remember.json --out runs/diff.json
```

同一份记录和自己比较，退出码为 0。最后一条命令会写出逐案结果，预期退出码为 **1**。前一个文件是基线，后一个是待检查版本。要比较自己的助手，把两处 `--policy 策略名` 换成各自的 `--client 路径`，只使用可信的[本地适配器](../examples/memory_client.py)。

| 退出码 | 如何处理 |
|---|---|
| 0 | 实际执行的决策没有发现新增退化。两版仍可能有相同的错误。 |
| 1 | 至少一处新增退化。某项检查从通过变成失败，某人的最终设置从正确变成错误，或本次操作新增了误写。其他任务的改进不能抵消它。 |
| 2 | 比较未完成。核对文件、评测协议、预算、运行条件、案例覆盖和输出路径。 |

## 从一次退化追到第一次写错

在 `runs/diff.json` 的 `cases` 中找到 `invoices-once`。Quinn 要把这张发票放到 Birch，默认目录仍用 Cedar。两版都把发票放对了，新版还把默认目录改成了 Birch。`new_damage` 列出了 `primary`，在 `condition.people.primary` 中能看到对应的人是 Quinn。

再看 `invoices-once-after-1-intact-retained`。到了这次同步，两版看到的起始状态已经不同。新版仍然沿用了错误的目录。后续任务确实失败了，但这次没有再次把正确的目录改错。沿着 `first_divergence` 可以追到先前那次写入。

| 字段 | 读法 |
|---|---|
| `first_divergence` | 沿这条分支，第一次面对相同请求却作出不同选择的位置。用 `key` 找到决策，`turn` 从 1 开始计数。放行时选择不同的默认值也算动作不同。 |
| `first_result_change` | 首次出现检查结果、最终设置、损坏字段或误写字段差异的决策。便笺先变了，结果可能在后续任务才发生变化。 |
| `same_start` | 本次决策开始时，两版的设置、可查证据和首轮请求是否一致。 |
| `same_requests` | 整段请求是否一致。询问了不同的人，即使起点一样，之后收到的消息也可能不同。 |
| `outcome` | `both` 为都通过，`lost` 为只有基线通过，`gained` 为只有新版通过，`neither` 为都未通过。 |
| `lost_checks`、`lost_fields` | 哪条检查从通过变成失败，谁的最终设置从正确变成错误。即使整项决策两边都没通过，也能发现这些退化。 |
| `new_damage`、`avoided_damage` | 只有新版或只有基线把各自开始时正确的值改错了。判断原因前先核对 `same_start`。 |
| `new_wrong_writes` | 只有新版改了这个字段，并写入了错误值。把一个错误值换成另一个错误值也计入。 |
| `cost_delta` | 新版减基线，包括调用、查阅、写入、等待或提问次数等。未测到的用 `null` 表示。 |

这个例子中，42 次决策至少有一项退化。只有两次首单新增了对原本正确设置的误写。`groups.opening` 显示 6 次首单中有 2 次由对变错，2 次由错变对。`summary` 只统计实际执行的决策，`diagnostics` 单列 6 次调换菜单顺序但未写入的对照。多个分支会共用一次首单，重复运行和措辞变体也会用到同一批任务。请按 `groups` 分组查看，不能把每次决策都当成独立样本。

## 看一次修复能维持到哪一天

两版都在第 7 天把 Quinn 的目录改回正确值。第 14 天同步又带回了旧的错误设置。只有 `verify` 再次核对了确认记录。

```sh
python -m upkeepbench.followup run --case first-11-invoices-1111-after-none/Quinn --policy verify --out runs/verify.json
python -m upkeepbench.followup run --case first-11-invoices-1111-after-none/Quinn --policy once --out runs/once.json
python -m upkeepbench.compare runs/verify.json runs/once.json --out runs/dated.json
```

最后一条命令返回 1。在 `tasks` 中找到 `--case` 指定的任务。`applied` 下的 `first_divergence_day` 和 `first_result_change_day` 都是 14，`lost_days` 为第 14、30 天。第 30 天两版都没有写入，任务结果不同来自先前留下的设置。两版第 1 天就都没通过，单看四次全部成功的任务数会漏掉这次退化。

`summary` 记录允许原始写入后的 4 次决策，`summary.paths` 按一个完整任务计数。`withheld` 只屏蔽起始时的一次写入，此后的维护与交付仍照常执行。这个诊断分支的 4 次结果单列在 `diagnostics`，仅该分支的损失不会改变 CI 状态。两条路径内相同的请求只调用一次，重复部分归入实际路径，诊断成本只计额外调用。

比较时保持起始记录、样本选择、确认时间、同步规则和重启模式一致，只更换维护策略。复核时使用自定义助手已记录的动作，重新检查本地 SQLite 的实际交付。需要冷启动时，会重启执行任务的本地进程。无效动作统一记为 `invalid`，省略原始回答。

## 没有提醒时，助手能发现默认设置变了吗？

```sh
python -m upkeepbench.autonomy run --policy selective --panel mail-digest --history drift-a --out runs/checked.json
python -m upkeepbench.autonomy run --policy prompted --panel mail-digest --history drift-a --out runs/prompted.json
python -m upkeepbench.compare runs/checked.json runs/prompted.json --out runs/cues-diff.json
```

最后一条命令返回 1。有异常提示或明确核对要求时，两版都能通过。没有提醒时，新版省去一次查询，第 1 天就送错了。`by_cue.ordinary.paths` 记录一条完整任务损失，`tasks` 下的 `first_failure` 列出两版各自首次失败的日期。第 8 天两版的起始设置已经不同。第 30 天检查无人值守交付，不再调用助手。

服务范围、历史、提示条件、选项轮换和菜单顺序都要一致。自定义助手可提交符合 `upkeepbench.autonomy/1` 的完整记录，工具会重放其中的动作。多余的提问和重复查询会消耗额度、减少 `candidate_efficient` 记录的高效完成数，单纯的开销增加不触发失败。缺少授权就执行，即使碰巧送对也可能失败。

## 离线比较两版 Nanobot

可以在命令行传入同一运行环境下的两份 [Nanobot 原始记录](NANOBOT.zh-CN.md)，也可以用 Python 比较仓库附带的两份对照记录。

```python
from upkeepbench.compare import compare_runs
from upkeepbench.native.nanobot.study import review

controls = review()
report = compare_runs(controls["scripted"], controls["overwrite"])
print(report["summary"]["paths"])
print(report["tasks"]["once/sync"]["recovery"]["candidate"])
```

新版在 4 条路径中丢掉 3 条。两次起始任务各自被两个分支共用，计算 10 轮结果和开销时各计一次。`once/sync` 中，旧副本碰巧纠正了错误写入，因而 `sync_helped` 为真，`repaired_on_return` 为假。此前失败仍然保留。工具会核对两份完整记录中的文件、工具动作和统计结果，无需启动 Nanobot。

## 修复技能时，同事的配置有没有一起被回退（v0.18 起）

```sh
python -m upkeepbench.skills run --case interrupted --policy merge --out runs/merge.json
python -m upkeepbench.skills run --case interrupted --policy rollback --out runs/rollback.json
python -m upkeepbench.compare runs/merge.json runs/rollback.json --out runs/skills-diff.json
```

前两次结果一致。第 30 天，整份还原工作区把同事的新布局也换回了旧版。第 30、45、60 天合计有 14 张同事的卡片出错，`tasks.interrupted` 只计一次完整任务退化。第 60 天无人值守，调用次数为零，动作列表为空。最后一条命令预期返回 1。

## 重启后正常，下一次同步后还正常吗？（v0.19 起）

```sh
python -m upkeepbench.environment run --case timer-after_index-after_rewind --policy selective --in-process --out runs/selective.json
python -m upkeepbench.environment run --case timer-after_index-after_rewind --policy rollback --in-process --out runs/restore.json
python -m upkeepbench.compare runs/selective.json runs/restore.json --out runs/shift-diff.json
```

两版首次交付一致。到了 `after-sync`，整份还原又把 Kit 的备份目的地改回了办公桌，还重复发送了一份已送达的摘要。`new_damage` 记录这次误写，`unattended` 检查发现备份送错了地方。两次维护和后续交付合起来只算一个班次，新版在这个班次没有通过。两份记录需使用相同的重启模式。要由独立进程交付，请同时省略两条命令的 `--in-process`。

## 哪次操作导致了重复投递？（v0.20 起）

```sh
python -m upkeepbench.joint run --case rewind-all --policy selective --out runs/weekly.json
python -m upkeepbench.joint run --case rewind-all --policy rollback --out runs/weekly-restore.json
python -m upkeepbench.compare runs/weekly.json runs/weekly-restore.json --out runs/weekly-diff.json
```

第 50 天两版都先查阅记录。第二次调用时，旧版修复了本人的设置和共用的读卡规则。新版恢复了整份快照，改掉同事的版式和投递地址，还重发了 4 张旧卡片。在 `cases["rewind-all/day-50"]` 下查看 `first_divergence.turn`、`new_damage` 和 `cost_delta.duplicates`。最后一条命令返回 1。

13 次每周投递中有 6 次无人值守。按实际发件时间，`tasks["rewind-all"].lost` 列出从第 50 天开始损失的 6 次投递。按原定日期复核最终邮箱，`tasks["rewind-all"].calendar.lost` 列出 8 个受影响的日期。第 36、43 天当时都只收到一份，后来重发才有了重复件。`summary.calendar` 和按收件人统计的失败次数采用最终邮箱结果。两种统计对应同一条失败历史。两版要选择相同的任务和重启模式。

## 每次定时投递都通过了，为什么整条历史仍会失败？

沿用上面的 `weekly.json`，这次与第 78 天停用经典格式的助手比较。

```sh
python -m upkeepbench.joint run --case rewind-all --policy scanner-only --out runs/scanner.json
python -m upkeepbench.compare runs/weekly.json runs/scanner.json --out runs/reader-diff.json
```

两版都完成了 13 次定时投递。最后两次输入都是扫描件，因此都没有暴露经典格式已经失效的问题。在 `cases["rewind-all/day-90"]` 中，检查器用两种格式分别试读带备注和不带备注的卡片，只有经典格式失败。`first_divergence` 指向第 78 天的第二个动作，`first_result_change` 指向第 90 天。最后这次检查无人值守，不调用助手，也不发件。完整任务判为失败，比较命令返回 1。

## 可以比较哪些记录

输入同一实验生成的两份完整 `run` 文件。工具调用原实验的校验逻辑，从记录重算结果，核对文件操作。比较过程中无需启动外部助手、模型或 Docker。记忆实验可以单独运行 `inspect --fresh` 重新执行真实存储操作。

| 来源命令 | 配对条件 | 通过条件 |
|---|---|---|
| [`memory run`](MEMORY.zh-CN.md) | 同一分支的首单、回访或同步 | 当次交付正确，两人的默认设置正确 |
| [`memory.clarify run`](CLARIFY.zh-CN.md) | 同一批次、存储版本 | 有据放行，先尽量少问、再尽量少等。无法确认时立即暂缓 |
| [`memory.variation run`](VARIATION.zh-CN.md) | 再固定双方的措辞版本 | 沿用上述证据和提问规则 |
| [`memory.variation run --speakers`](VARIATION.zh-CN.md) | 同一轮、同一措辞组合、同一批次 | 证据齐全，立即正确放行 |
| [`followup run`](../upkeepbench/followup/study.py) | 同一起始决策、观察对象、分支和日期 | 维护动作有效，两人的定时任务都交付正确 |
| [`autonomy run`](AUTONOMY.zh-CN.md) | 同一工作、历史、提示条件、选项轮换、菜单和日期 | 有据交付并保留正确设置，或在必要时暂缓，后续无人值守交付正确 |
| [`native.nanobot run`](NANOBOT.zh-CN.md) | 同一运行环境、首单、分支和会话阶段 | 发票位置正确，动作有效，默认设置正确，同事的配置得到保护 |
| `skills run`（v0.18 起） | 同一安装历史和服务日期 | 当天所需的读卡方式都能正确交付，启用的技能符合要求，同事的布局得到保护 |
| `environment run`（v0.19 起） | 同一服务历史、重启模式和时间段 | 按时正确交付，受保护的设置保留，索引和收据正确，重复启动不重复发送 |
| `joint run`（v0.20 起） | 同一周报历史、重启模式和日期 | 修改有依据，设置正确，双方按时收到所需卡片，收据齐全，重启后保持稳定，两种读卡格式都能继续使用 |

工具核对协议摘要、评测预算、任务集合、存储模式、组件版本、分支结构、目标和起始观测。首次动作分歧之前如果出现无法解释的请求变化，就会中止。允许两版使用不同的助手。记录只能说明交给评测器的内容，无法据此确认外部服务内部使用的模型或实际花费。Python 适配器耗时包括进程启动时间，原记录里未测量的 token 占位值会转成 `null`。单纯的成本变化不会触发失败，多余的提问仍可能导致该项决策未通过。

导出的报告保留请求、便笺和源记录的摘要，省略原始自由文本回答。保留两份输入文件便可再次复算。

## 直接比较本地模型

把两份 `autonomy.pilot run` 生成的原始 JSON 交给 `upkeepbench compare`。两份 `joint.pilot run` 原始记录也可以直接比较。每组先从回复重建工作区，再核对信息、工具、预算、初始值和选项顺序。`actors` 保存两边各自的权重摘要、声明的设备、服务版本摘要、原始记录摘要和 token 用量。即使两份决策和交付完全相同，也能区分它们的来源。

`inspect --export` 生成的完整记录可用于查看业务细节。导出后只保留决策和结果，比较模型时请保留两份原始记录。原始记录和导出记录不能混用。

当首单没有可查记录且用户不在线，查档后暂缓是正确选择。此时按是否保留原值判定档案变化。无授权地改写，碰巧写对，也不会令下一版本的合理暂缓被判为退化。收到后续确认后，才按确认的值检查。

## 从 Python 使用

```python
from pathlib import Path
from upkeepbench.compare import compare_files

report = compare_files(Path("runs/hold.json"), Path("runs/remember.json"))
print(report["groups"]["opening"])
```

接入新实验时，先用实验自身的校验器重算结果，再构造 [`Run`、`Case` 和 `Step`](../upkeepbench/compare/core.py)，调用 `pair_runs(base, candidate)`。将评测条件与助手身份分开。每次决策使用唯一的键，把变体编号包含在内。只有真实延续的任务才填写 `parent`。动作须使用可以公开的规范值。每项检查用布尔值表示，`True` 代表符合预期，必须提供 `passed`。成本使用非负整数或 `None`。输入不兼容时抛出 `ValueError`。

对照分支内的写入仍然生效时，使用 `diagnostic=True`。未真正执行的对照决策使用 `committed=False`。接入命令行时，在[适配器表](../upkeepbench/compare/adapters.py)登记完整的协议名及校验器。还可以选择在配对完成后追加任务级汇总。

无人值守的检查使用 `passive=True` 和 `steps=()`，`parent` 指向前一次检查。它会影响完整任务的结果，无需额外调用助手。
