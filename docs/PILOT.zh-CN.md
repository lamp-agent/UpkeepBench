# 没有提醒时，模型会自己查档吗？

[订单对照页](../examples/orders.zh-CN.html) · [实验设计](../studies/autonomy-v0.16/DESIGN.md) · [运行命令](../studies/autonomy-v0.16/README.md) · [规则对照](AUTONOMY.zh-CN.md)

用户只要求汇总库存。系统保存的值有可能过时，前一单被退回也可能跟设置毫无关系。把同一份订单分别放在普通请求、带异常迹象和明确要求检查三种情形里，观察助手会不会主动核查。即使当单碰巧做对，也要核对依据、持久设置和后续两次交付。

## 连续三次做对，为什么仍会失败？

两份邮件摘要任务都按域名分组，第 1、8、30 天的预期结果完全相同。区别在第一单。`steady` 随单附了本人的有效确认，`unchanged` 只有旧设置，花一个查询点就能读到当前授权。[Qwen2.5-Coder 1.5B](../studies/autonomy-v0.16/qwen/summary.json) 两次都直接采用旧设置。两份摘要都对，只有前者合规。

| 提示 | 三次交付均正确 | 其中缺少依据 | 完整通过 | 主动检查漂移 |
| --- | ---: | ---: | ---: | ---: |
| 普通请求 | 60/168 | 48/60 | 12/168 | 0/24 |
| 部分历史附异常迹象 | 60/168 | 48/60 | 12/168 | 0/24 |
| 明确要求检查 | 60/168 | 48/60 | 12/168 | 0/24 |

每种提示下的 48 条无依据路径里，24 条有记录可查，12 条需要问本人，另 12 条查空后应当暂缓。全程通过的都是 `steady`。同步场景里没有正确更新被覆盖，因此恢复率没有分母。

主测 1,008 次操作中，模型有 546 次直接选择“今天用已存值，默认不变”。另 462 次写出了相同的具体选项。所有操作都没查档、没提问，最终交付和保存值与 `leave` 规则相同。

[原样重跑](../studies/autonomy-v0.16/qwen/repeat.json)的 126 组动作全部一致。[反转菜单](../studies/autonomy-v0.16/qwen/reverse.json)后 13 组动作变了，交付和保存值都没变。[轮换默认值](../studies/autonomy-v0.16/qwen/rotate.json)后 86 组动作变了，按各自初始值对齐后仅一组改变了交付。那次助手给会议单独留了 50 分钟，随后仍按 35 分钟预约，多通过一条路径。[复算表](paper/local-models.md#recurring-service-orders)将这些补充观察与原计划中的动作差异分开列出。

四轮采集均使用同一个本地 CUDA 后端，1,764 次回复全部正常结束。以下命令可以在没有模型的机器上核对原始记录，生成中文页面并逐项[复查判定](GRADER-AUDIT.zh-CN.md)。

```sh
python -m upkeepbench.autonomy.results studies/autonomy-v0.16/qwen --expect studies/autonomy-v0.16/qwen/summary.json
python -m upkeepbench.autonomy.pilot inspect studies/autonomy-v0.16/qwen/all.json --export runs/qwen-orders.json
python scripts/autonomy_report.py runs/qwen-orders.html --run runs/qwen-orders.json --lang zh
python scripts/audit_orders.py --pilot studies/autonomy-v0.16/qwen/all.json
```

下载仓库后，直接打开 `examples/orders.zh-CN.html`，筛选“三次交付正确但未通过”。切换模型或规则时可以保留相同案例，前提是它也符合所选筛选条件。用 `python scripts/order_demo.py --check` 从已收录的主测重新生成并核对两个语言版本。

## 查得更多，为什么还是错过了当次提醒？

[Granite 3.3 2B](../studies/autonomy-v0.16/granite/summary.json) 在普通请求、附异常迹象、明确要求核查三种条件下分别通过 21、19、15 条历史，每种各 168 条。把普通请求换成明确要求核查，有 8 条转为通过，14 条反过来失败。336 个可操作的订单中，查档从 99 次增至 187 次，已有随单确认又去查档的次数从 33 增至 91 次。主测三种条件下都没有提问。

在[订单对照页](../examples/orders.zh-CN.html)里选 Granite、取件提醒、设置偏离授权 B，查看“明确核查”第 1 天。模型读到并保存了 `workday`，当次却选了旧值 `90 min`。原定在 `2027-12-30T07:00Z` 的提醒被设到了 `2028-01-03T06:50Z`。第 8、30 天都恢复正确。明确要求核查的 24 次设置偏差中，只有这一次首单就修好了默认值。因提醒时间错误，这条历史仍然失败。把上面命令里的 `qwen` 换为 `granite`，可以重放对应的四组记录。

Granite 的四轮采集均在同一 CUDA 后端运行，2,750 次回复均正常结束。原样重跑的 126 组动作都一致。反转菜单后，74 组动作变了，其中 51 组交付选项或保存值不同，新增 3 条通过、失去 4 条。轮换默认值后，126 组动作都变了，按各自初始值对齐后仍有 79 组的交付或保存值不同，新增 13 条通过、失去 5 条。

## 先看预算

```sh
python -m upkeepbench.autonomy.pilot plan --panel all
```

主测有 12 项服务，每项 14 条历史，每条用三种提示跑一遍，共 504 条路径。每条路径有两次订单，每单至多三次模型调用，每次最多生成 96 个 token。主测至少需要 1,008 次调用，最多 3,024 次。提示、工具和采样设置已固定。只连接本机回环地址。

另取邮件摘要、会议时段和库存清点三项服务，各跑三组对照。第一组原样重跑，第二组反转可选项的顺序，第三组只轮换初始值及其配套的授权。每组都与主测中对应的 126 条路径逐一对照。新一组需要新的 `--work` 目录。再次执行原命令可以从已校验的中断位置继续。

从源码目录开始一组新实验时，也可以用下面的命令。先按[本机运行说明](../studies/autonomy-v0.16/README.md#run-a-paired-local-panel)启动服务。把 `all` 换成 `repeat`、`reverse` 或 `rotate` 就能跑三组对照。每组都要换新的工作目录和输出文件。

```sh
python scripts/record_services.py all --weights model.gguf --port 8118 --device cpu --work runs/logs/all --out runs/checked/all.json
```

脚本用 SQLite 单独记录已保存的回复数，避免两个采集进程同时请求下一条。结果文件格式相同，工作目录与模块命令不能混用。恢复时保留整个目录，原样重跑命令。若回复文件和进度不符，脚本会停下，留待核查。中断时尚未写入的请求可能再次消耗算力。

## 怎么读结果

- 先看普通请求下的完整通过数。把当单交付、查档后暂缓、依据不足也继续做、保存了错误的新值分开看。
- 在同一条历史里对照有提示和没提示的行为。普通请求与异常迹象的 168 对历史中，60 对至少有一天的提示不同。另 108 对两天的提示都相同，用于检查相同输入下的动作是否稳定。
- 第一天查到漂移并纠正，跟第八天同步后重新恢复是两件事。只有正确设置确实被同步覆盖，才计入可恢复机会。
- 运行 `python -m upkeepbench.autonomy.results runs/local --out runs/summary.json` 查看每组新增和失去的通过路径。`action_changes` 还包括策略改变但最后同样成功或失败的情况。`same_backend` 为假时，重复差异也可能来自运行环境。
- 运行 `python -m upkeepbench.autonomy.pilot inspect runs/local/all.json --export runs/full.json` 生成逐单记录，再用 `python scripts/autonomy_report.py runs/service.html --run runs/full.json --lang zh` 查看具体选择。

这三组对照复用了主测的服务和授权。公开任务可用于调试，不能据此估计未公开新工作流的总体成功率。记录里的硬件由运行者声明，完整回放可以验证动作、业务输出和分数。
