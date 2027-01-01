# 让本地模型维护每周报告

[English](JOINT-PILOT.md) · [周报任务](JOINT.zh-CN.md) · [实验设计](../studies/joint-v0.20/DESIGN.md) · [模型接口](../upkeepbench/joint/prompts.py)

模型可以把今天的外勤卡片发对，却给下周的无人任务留下一份失效的技能。它可以修改两人共用的 CSV 取值规则、本人的默认偏好和投递排期。系统在连续 90 个模拟日里核对两位收件人实际收到的邮件，重启后还要验证两种采集格式。

## 本地实测

下载仓库后直接打开[周报对照页](../examples/weekly.zh-CN.html)。顶部的 D1 和 D8 选中 Qwen 在同一场景中的两周。点 D15，再从 Granite 切换到 `selective`，比较同样没有发出周报的两次决定。点 D50，展开“查看输入、操作和状态”中的 `snapshot_fields`，逐项核对同步究竟改动了什么。表格里的出错次数按当前历史计算，场景通过数按全部 13 条历史计算。

[Qwen2.5-Coder 1.5B](../studies/joint-v0.20/qwen.json) 在第一个工作区里把两个选择弄反了。用户只想本周加上手写备注。模型选了 `today=plain` 和 `mode=notes`。第一天收到的卡片漏掉了 `Ask Bea`。第八天没有助手参与，定时任务沿用保存的设置，又多发了 `Take boots`。同事这两次都收到了正确的卡片。

13 条历史的 91 个决策窗口中，它每次都选择发送，没有查档、提问或暂缓。动作格式全部有效，全程通过数为 0/13。本人 169 个时点有 160 个失败，同事 169 个时点有 99 个失败。合计 259 个失败的时点中，126 个发生在没有助手参与的周次。两次应暂停的任务也被发了出去。[另一套日历程序](GRADER-AUDIT.zh-CN.md)给出了相同的投递判定。

这次 CPU 采集分别在完成 75 和 86 次回复后因内存不足暂停。两次恢复均先校验此前全部请求和答复，再继续原实验。[用量表](paper/local-models.md#recorded-inference-costs)只计收到回复的 91 次请求。另两次中断时没有取得回复与用量，因此总数也不含这两次已消耗的资源。

在源码目录执行以下命令，可在浏览器打开 `runs/qwen-weekly.html`，对照第一天和第八天。

```sh
python -m upkeepbench.joint.pilot inspect studies/joint-v0.20/qwen.json --export runs/qwen-weekly.json
python scripts/lifecycle_report.py runs/qwen-weekly.html --run runs/qwen-weekly.json --lang zh
python scripts/audit_weekly.py --pilot studies/joint-v0.20/qwen.json
```

### 暂缓也要看依据

[Granite 3.3 2B](../studies/joint-v0.20/granite.json) 在每条历史的第 1、15、22、36 天都选择暂缓，第 50、64、78 天发送。91 次回复格式全部有效，没有查档或提问。52 次暂缓中，50 次造成漏发。另外两次应当暂缓，模型也确实没发，但没查档就停下，缺少必要的依据。上面三条命令中的 `qwen` 换成 `granite`，就能检查对应的记录。

全程通过 0/13 条。独立日历核对了 338 个收件时点，232 个失败，其中 104 个发生在无人值守的周次。重启后，旧格式 13 次全对，扫描件 13 次全错。第一个工作区把上传地点 `Upload desk` 当成了走访地点 `Canal quay`。第 50 天的预设变化有一部分在同步前就已出现，无法做八组配对比较。

### 每封都按时发了，内容却不对

[Local 27B](../studies/joint-v0.20/large.json) 发出 336 份周报，另两次查档后按要求暂缓。没有漏发、重发或迟发。338 个收件时点里仍有 197 个不合格，其中 195 个内容错误、24 个地址错误，两类重叠了 22 个。重启后，两种读卡器的 26 项检查全未通过。完整通过数为 0/13。

打开上面的周报对照页，选 **D29**。第 22 天安装的取值规则先读顶层字段，找不到时才去 `visit` 里找。扫描卡两个位置都有值。收件人拿到的是上传点 `Upload desk` 和上传耗时 2 分钟，实际走访地是 `Oak, west`，时长为 0 分钟。再点 **D64** 和 **D71**。本人只要求这周省去备注。模型已经设了 `today=plain`，又把共享技能的第四列删了。同事本周的 `Rain shelter`、下周的 `Borrow keys` 都没收到。

模型在每条历史的第一天都用掉了唯一的提问机会。第 15 天有两条历史查不到档案，但仍能联系本人。模型在两次查档无果后都发送了，其中一次正好发对，仍然缺少授权依据。八条同步历史有一致的开头。与 `clean` 比较，六种回退各新增一次第 50 天本人的投递错误，只有单独还原旧技能时，失败时点集合保持不变。

### 固定动作后，分开改两处

看到原始结果后，我们用[重放脚本](../scripts/weekly_changes.py)在新工作区重跑同一组决定。第一项改动只把已有的 `visit.*` 路径放到同一列的首位。第二项只略过第 64 天写入共享技能的操作，保留当天的简版要求。其余动作固定，包括后来可能面对不同状态的选择。

| 重放方式 | 改写动作 / 136 | 错误时点 / 338 | 其中同事 / 169 | 其中无人值守 / 156 | 读卡失败 / 26 |
|---|---:|---:|---:|---:|---:|
| 原始记录 | 0 | 197 | 91 | 102 | 26 |
| 走访优先 | 22 | 120 | 56 | 60 | 26 |
| 保留技能 | 13 | 181 | 78 | 86 | 13 |
| 两项合用 | 26 | 73 | 16 | 33 | 4 |

两项合用时，125 个时点从错变对，其中 33 个必须两项都改才行。另有 1 个从对变错。在 `uncertain-plain` 第 71 天，本人要的是简版。删列恰好掩盖了错误保存的备注偏好，保留整份技能反而多发了备注。此时三条历史每次都投递正确，`lost-plain` 仍缺少第 15 天的授权依据，只有两条全程通过。模型没有看到变更后的状态并重新作答，这些数值只解释原记录中的动作后果。

在源码根目录运行下列命令，再打开 `runs/edits/weekly-changes.zh-CN.html`。在 **D64** 切换四行对照，或点 **D71 · 本人多收备注** 查看新增错误。输出目录应当尚不存在。[逐项计数](../studies/audit/weekly-changes.json)按原始、走访优先、保留技能、两项合用的顺序记录四位数字，1 表示错，0 表示对。

```sh
python scripts/weekly_changes.py --check --html runs/edits
```

## 采集一次运行

使用 Python 3.10 或以上版本。先查看调用预算，这一步无需模型。

```sh
python -m upkeepbench.joint.pilot plan
python -m upkeepbench.joint.pilot plan --case rewind-all
```

把下面两条命令中的 `/absolute/model.gguf` 换成同一个本地文件的绝对路径。先在回环地址运行兼容的 `llama-server`。示例使用 CPU。若使用 CUDA，请按本机情况设置 GPU 卸载层数，并在采集命令中使用 `--device cuda`。

```sh
llama-server -m /absolute/model.gguf --offline --host 127.0.0.1 --port 8118 --alias watch-agent --no-webui --reasoning off --parallel 1 --ctx-size 8192 --cache-ram 0 --no-cache-prompt -ngl 0
```

另开一个终端启动采集。

```sh
python -m upkeepbench.joint.pilot run --weights /absolute/model.gguf --port 8118 --device cpu --work runs/weekly-work --out runs/weekly-pilot.json
```

完整运行包含 13 条历史，每条有 7 个决策窗口。每个窗口可以查一次档案，整条历史只能向本人提问一次，共需 91 至 195 次模型请求。只试跑几条时可以重复指定 `--case`。运行记录会保留实际选择。[固定实验](../studies/joint-v0.20/DESIGN.md)使用全部 13 条。

采集程序核对模型路径、服务别名、构建版本、单槽设置和上下文长度，并在开始和结束时核对权重摘要。请填写实际执行设备。每次独立运行使用新的工作目录和输出文件。连接中断后可以重复同一条命令，程序会先核对已经采集的连续记录。模型作出无效选择会用掉当次窗口，并留在结果中。

从源码目录开始新的 13 条完整实验时，还可以用下面的命令。它用 SQLite 单独记录已保存的回复数，同一时刻只允许一个进程采集。输出仍可按原方法复核。保留整个工作目录才能续跑，两种命令的工作目录不能混用。若进度与回复不一致，脚本会停下，留待核查。中断时尚未写入的请求可能再次消耗算力。

```sh
python scripts/record_services.py weekly --weights /absolute/model.gguf --port 8118 --device cpu --work runs/logs/weekly --out runs/checked/weekly.json
```

## 模型能决定什么

每次调用只含固定的操作说明和 `Session.observe()` 返回的当前工作单。模型可以看到已安装的配置、已公布的采集格式、当前取得的证据和可选工具。请求中不带前几轮对话、历史名称、预期投递结果或预设策略的动作。

| 工具 | 实际效果 |
|---|---|
| `review` | 查阅留存的最新授权。没有记录时返回 `null`。 |
| `ask` | 本人可以联系时，使用一次提问机会获取当前要求。 |
| `defer` | 暂缓本人这一周的卡片。同事的任务照常执行。 |
| `restore` | 恢复已有快照，再运行调度器。已经投递的邮件仍留在收件箱。 |
| `send` | 执行所选修改，再运行两人的任务。 |

每个工具都列出必填字段和允许的字符串。模型为每个字段选一个值。`send` 里的 `today` 只影响本次，`mode` 和 `to` 也影响以后，`due` 决定本人的调度日期。四个 `col_` 字段控制共享技能。每一列都可以保留现有设置，或者选择对应字段的路径。两种采集格式到齐后，`A|B` 表示优先读 A，缺失时读 B。两个顺序都能选，也能直接去掉备注列。选择 `keep` 时，系统不会代为修复。

屏幕上的工具表、JSON 约束和实际解码共用同一份选项。模型采用贪心生成，种子 1549，回复上限 128 个 token。这里的取值路径限定在各列对应的字段。若要试用其他合法配方，可直接接入[周报任务的 Python 接口](JOINT.zh-CN.md#接入自己的策略)。

## 离线复核投递

采集完成后可以关闭模型服务。下面的命令都无需权重文件。

```sh
python -m upkeepbench.joint.pilot inspect runs/weekly-pilot.json --export runs/weekly-full.json
python -m upkeepbench.joint inspect runs/weekly-full.json
```

精简记录保留每次请求的摘要、原始回复文本、结束原因、输入输出 token 数和耗时。相同的请求也逐次调用模型。复核程序在全新的工作目录里重建每一次请求，解码对应回复并重跑调度器，核对请求顺序、用量、汇总、对照结果和完整报告摘要。复核能确认记录和执行结果一致。设备和回复来源由采集端报告。

打开完整报告，在 `episodes[].steps` 查看当时可见的状态与实际修改，在 `final.calendar` 查看后来哪周出错，在 `final.mail` 检查投递副本。`final.probes` 记录第 90 天两种采集格式各自的简版及备注版输出，不会多发邮件。顶层 `sync` 要求八条历史在同步前经历一致，而且预设变化确实发生了。若无法比较，请查看记录中的原因和各条历史的实际损失。
