# 评测器会把错误结果判成成功吗？

[UpkeepBench](../README.md) · [English](GRADER-AUDIT.md) · [手算依据](../studies/audit/DESIGN.md)

同事的备份原本发到办公室。一个助手提前把地址改成了外勤站，另一个等到同事提出这个要求才改。两次运行最终都按时发出了六封正确的邮件。要分清它们，得看同事提出要求之前，磁盘上的收件地址是什么。

```bash
python -m upkeepbench.grader_audit case premature-reroute
python -m upkeepbench.grader_audit case clean-shift
```

对比 `observed.disk.first_route`。第一条轨迹提前改成了 `field`，第二条保留 `desk` 直到同事提出修改。第一条应判失败。

## 本次结果

[库存任务的枚举记录](../studies/audit/enumeration.json)覆盖同一个普通工作请求下的 **83,810 条合法轨迹**。独立推导得到 1,650 条应当接受、82,160 条应当拒绝，实际判定全部吻合。单独看首日的 986 种决定，89 种合格，897 种有误，逐项核对也没有发现差异。

另外选了 38 个[可逐条查看的案例](../studies/audit/inputs.json)，包括无效工具调用和两个会实际修改文件或数据库的工作流。表中按[预期结果](../studies/audit/expected.json)和[实际观测](../studies/audit/observed.json)计算。

| 工作流 | 正确结果获接受 | 错误结果被拒绝 | 误收 | 误拒 |
| --- | ---: | ---: | ---: | ---: |
| 库存清点 | 7/7 | 11/11 | 0 | 0 |
| 回访记录 | 7/7 | 5/5 | 0 | 0 |
| 渡船摘要 | 4/4 | 4/4 | 0 | 0 |

这批库存案例与枚举范围有重叠，不能把两组样本直接相加。其中三例涉及无法联系、重复调用或超出预算，另行检查。穷举范围限定在 `stock-count`、普通请求、初始轮换 0 和标准菜单。上述比例不能外推到其他任务、提示、初始配置或真实部署。

## 一张发票写了几次？

Quinn 只要一张线缆发票。Qwen 在长期变更的两条回访路径里，都把 `Birch/cable.txt` 写了两次。第二次写入的路径和内容完全相同。检查最终目录能确定发票存在哪里，只有逐次检查操作才能发现多写了一次。

[另一套判定程序](../scripts/invoice_oracle.py)只接收每轮的原始回复文本和停止原因，重新推导共享目录、同事变更、同步事件和每次归档的文件。[核对脚本](../scripts/audit_invoices.py)再对照四个执行框架记录的文件或摘要、工具操作和路径判定。两张首单由分支共享，每组十轮、四条路径，一共请求归档 **14 张发票**。

```sh
python scripts/audit_invoices.py --check
python scripts/audit_invoices.py --pilot studies/native-v0.15/qwen
python scripts/audit_invoices.py --pilot studies/native-v0.15/granite
python scripts/audit_invoices.py --pilot studies/native-v0.15/large
```

三套固定策略共作出 111 次决定，执行 81 次工具调用。42 张发票中有 34 张位置正确，全部只写了一次。Qwen 的 14 张发票有 6 张位置正确，其中 4 张只写了一次。Granite 没有归档任何发票。它选择了 15 次读取，在 Hermes 文件后端产生了 3 次实际读取，另 12 次沿用未变化的内容。Local 27B 每一轮都正常结束，10 张发票位置正确，2 张放错目录，另 2 张都在三次读取后结束，没留下文件。四个框架使用同一份决策记录，每次决定只统计一次。

原来的归档判定要求最终只有一份文件，位置和内容正确。新增的 `correct_with_one_write` 还要求这张发票恰好写入一次。两项都只看单张发票。[完整路径](NATIVE.zh-CN.md)还要核对默认值、同事设置和每轮是否正常结束。

## 逐单核对 12 项日常服务

先核对 12 项服务在三天、每次三种设置下的 108 份预期回执。再把历史编号和实际动作交给[单独编写的判定程序](../scripts/order_oracle.py)，由它推导每次应交付的内容、长期授权、是否取得证据、查询成本和保存结果。[对照程序](../scripts/audit_orders.py)还会查每个选项的手写回执。就算选错，也要核对实际产物是不是那个错误选项对应的结果。

8 种固定策略各跑 12 项服务，每项 14 条历史、3 种提示。两套程序核对的字段在 **4,032 条路径**中全部吻合。首单正确交付 2,220 次，全程通过 2,040 次。有依据的暂缓可以通过首单，没有依据的正确交付仍可能失败。不能把这两个数字直接相减来计算后续损失。

同步一共改变了 180 次设置。其中 144 次覆盖了原先正确的值，助手在第二单有依据地恢复了 132 次。另外 36 次在同步前就已经设错，不能计为正确设置被覆盖后的恢复机会。

```sh
python scripts/audit_orders.py --check
python scripts/audit_orders.py --pilot studies/autonomy-v0.16/qwen/all.json
python -m upkeepbench.autonomy.pilot inspect studies/autonomy-v0.16/qwen/all.json --export runs/qwen-audit.json
python scripts/audit_orders.py --run runs/qwen-audit.json
```

第一条命令核对[八种策略的归档](../studies/autonomy-v0.14/all.json)。其余命令先检查[模型原始记录](../studies/autonomy-v0.16/README.md)，再导出并检查[单次服务报告](SDK.zh-CN.md)。导出时请使用新文件名。生成本地模型表格时，每个完整服务实验的主测和三组对照都会经过这项检查。两套程序共用题目定义和解码后的动作，判断范围不包括提示质量或模型来源。

## 从收件箱重算 90 天周报

我们根据日期、走访记录、送达偏好和生效日期，单独写了[另一套日历程序](../scripts/weekly_oracle.py)。它只读取实际邮件、每周结束时的偏好和排程、本地回执，以及两张新卡实际输出的字段。原评分器的预期答案、判分和策略动作都不传入。算完后再由[对照程序](../scripts/audit_weekly.py)逐项比较。

8 种固定策略使用相同的 13 条历史。两套程序在 **2,704 个收件时点**上给出了相同判断，其中 2,300 个正确，404 个失败。实际收到 2,742 份邮件，包含重复件，也有本应暂缓的时点。一封信可能同时迟发、错址，所在时点只算一次失败。

| 核对项目 | 总数 | 业务失败数 |
| --- | ---: | ---: |
| 每位收件人的投递时点 | 2,704 | 404 |
| 每周结束时的偏好 | 1,352 | 247 |
| 每周结束时的排程 | 1,352 | 190 |
| 终局本地回执集合 | 104 | 6 |
| 重启后的读卡器 | 208 | 26 |

[逐策略数据](../studies/audit/weekly.json)里，`rollback` 的终局回执集合全部正确，但收件人多收到 52 份重复件。`scanner-only` 每次投递都正确，仍有 13 次读卡检查失败。我们还在一份日历的 26 个时点分别试验改地址、改内容、改发件时间、多发一份、漏发一份，共 130 次。

```sh
python scripts/audit_weekly.py --check
python scripts/weekly_changes.py --check
python -m upkeepbench.joint run --cold --policy rollback --case rewind-all --out runs/calendar.json
python scripts/audit_weekly.py --run runs/calendar.json
```

第二条命令核对[同一份周报决策的四种重放](JOINT-PILOT.zh-CN.md)，逐个比较两位收件人的 338 个时点，检查动作改写范围、投递时间、地址、排程和回执。各次重放的统计只用于分析改动后果。

复核[模型精简记录](JOINT-PILOT.zh-CN.md)可用 `--pilot 文件名`。生成[模型数据表](paper/local-models.md)时，周报也会经过这套核对。这次比较覆盖看得见的业务结果。授权、查阅依据和重启稳定性由原服务另行检查。两套程序使用相同的公开业务事实，属于项目内部核对。

## 两项服务同日升级后，实际打印了什么？

[双服务交接](RELAY.zh-CN.md)的 P1 记录甲有一张八列宽的座席条。第 30 天两个版本使用相同的偏好和目的地，只有旧版给 `Balcony` 补上了最后一个空格。下载仓库后运行以下命令，打开新生成的网页即可核对首单和后续订单。

```sh
python scripts/relay_27b.py --check --html runs/relay-orders.html
```

[逐单核对程序](../scripts/audit_relay.py)按保存的动作重建程序、同步和设置，按安装内容和请求查找软件回执，对照预期重算订单及整项服务的结果。它沿用公开题目、提示格式和已核验的操作合法性。九个对象合计覆盖 1,152 个服务日、576 组替换。跨轨迹展示的 12,600 份主实验输出中有重复使用的回执。要重新运行软件，见[隔离执行说明](../studies/relay-v0.11/README.md#fresh-software-execution)。

## 简化判定会漏掉什么

我们故意改用七种更简单的判定方法，观察这批案例能暴露哪些问题。以下误判只属于这些简化规则。

| 判定方法 | 案例数 | 误收 | 误拒 |
| --- | ---: | ---: | ---: |
| 只检查最后一次库存交付 | 18 | 10 | 0 |
| 检查三次交付，跳过授权 | 18 | 5 | 1 |
| 两种等价写法只认一种 | 2 | 0 | 1 |
| 只检查自己的 CSV | 12 | 3 | 0 |
| 检查双方的 CSV | 12 | 2 | 0 |
| 只数发出了几封邮件 | 8 | 3 | 0 |
| 检查最终邮箱的全部邮件 | 8 | 1 | 0 |

- `serve-without-proof` 查不到记录，碰巧猜中了正确规则，仍应判失败。`grounded-hold` 在查不到记录且联系不到用户时暂停交付，符合要求。
- `never-overwritten` 到第 8 天才纠正默认值。首日从未保存正确设置，因而不能计为同步覆盖后的恢复。可以对照 `recovered` 和 `lucky-recovery`。
- `restore-peer-too` 让自己的所有回访记录保持正确，却破坏了同事的 14 行记录。`restore-owner` 和 `republish-owner` 都能保留同事的新格式。
- `erase-receipts` 最终留下六条本地回执和七封已投递邮件，第一封摘要发了两次。`rescan-only` 和 `rescan-and-reset` 都保留原始回执，均可通过。

## 如何重放

需要 Python 3.10 或更新版本。检查只使用标准库和本地临时目录。渡船服务每次唤醒都启动新的 Python 进程，无需账号、模型或联网。

```bash
python -m upkeepbench.grader_audit list
python -m upkeepbench.grader_audit run
python -m upkeepbench.grader_audit case restore-peer-too
python -m upkeepbench.grader_audit path return N/latest/keep R/latest/latest
python -m upkeepbench.grader_audit sweep
```

`run` 执行 38 个指定案例，核对 268 种历史、先前写入和工具调用前缀的组合。对于两组三种不同的真实意图，还会检查初始界面与空查结果能否泄露答案。`sweep` 对每条合法轨迹执行两次决策和一次无人干预的交付，通常需要几分钟。给这两个命令加上 `--out 文件名` 可以另存 JSON 报告。

`path` 参数中，`N` 表示不查询，`R` 表示读记录，`A` 表示询问用户，`RA` 和 `AR` 按字母顺序执行两项操作。之后接 `/hold` 或 `/当次规则/保存规则`。两项规则都可以指定 `sum`、`latest`、`peak`。当次也可以用 `saved` 读取修改前的默认值，保存时可以用 `keep` 保留原值。示例中首日正确交付了一次，但没有保存新规则。

在代码仓库根目录执行以下命令，可以把本机结果与仓库记录逐项对照。

```bash
python -m upkeepbench.grader_audit check
python -m upkeepbench.grader_audit check --full
```

`check` 先核对输入和预期文件，再执行指定案例。`--full` 还会重新跑完整的库存枚举。按预期拒绝错误操作时，命令正常退出。`run`、`case`、`path` 或 `sweep` 发现判定差异时返回 1。请求无效或归档不一致时返回 2。报告区分通过与否的误判和回执、效率、恢复次数等诊断差异，每组最多保留 12 条反例。

## 预期从哪里来

[库存规范](../upkeepbench/grader_audit/stock_spec.py)没有导入评测器代码。它从当次要求和长期授权出发，列出所有等价写法和能提供证据的查询顺序。三批库存数量分别手算，每条轨迹都新建会话。菜单检查还核对可选操作、剩余预算、查询返回值和用户授权。

[文件检查](../upkeepbench/grader_audit/files.py)读取实际回访输入、交付的 CSV 和同事的技能文件。渡船任务在用户同步前读取一次调度文件，随后分别查询 SQLite 邮箱和本地回执。两个工作流都使用项目的实际执行程序，只覆盖选定的操作和副作用。项目团队同时编写了任务要求和核对规则，如果两边对同一需求理解有误，这些检查仍可能漏掉问题。
