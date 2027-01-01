# 保管方如何核对一次盲测

[UpkeepBench](../README.zh-CN.md) · [English](BLIND.md) · [案例收集与分组](INTAKE.zh-CN.md)

助手交付了第一张发票，却覆盖了同事的偏好。这两件事都要计入结果。保管方可以在本地核对执行方与复核方的逐题记录，只分享汇总结果，保留题目、参评方、版本和复核方的私密性。

工具只读取已有记录。它不启动参评程序、不执行材料文件，也不联网。使用 Python 3.10 或更新版本即可。

## 先用公开样例演练

在仓库根目录运行以下命令。每次演练都要使用新的输出目录。

```sh
python -m upkeepbench.blind rehearse examples/contributions --out runs/blind/example
python -m upkeepbench.blind check runs/blind/example/summary.json --plan runs/blind/example/plan.json
```

两个公开开发案例属于同一关联组。演练程序自行生成两份示意记录，其中一个分支有六次调用、漏办后续业务并影响了同事。汇总中应显示 `mode=rehearsal`、一个分支超预算、完整通过率 `complete=500000`，即 50%。本次演练没有参评程序和独立复核者。具体输入格式见输出目录下的 `local/executor.json` 和 `local/reviewer.json`。

## 执行前先固定计划

1. 按照[案例收集流程](INTAKE.zh-CN.md)使用 `--require-candidates` 核对材料。清单中要包含开发记录、统一后的别名和关联关系。公开的材料承诺与私有的 opening 文件分开保存。每次候选评测必须覆盖该承诺里的**全部候选组**。
2. 选定清单中的一个参评方、已获授权的执行方和另一个复核团队。复核方要与执行方、保管方、所有参评方、材料所有者和作者分开。均使用内部代号。执行前取得冻结协议与参评版本各自的 SHA-256 摘要。
3. 在案例收集时的受控目录继续操作，用虚拟环境中安装的冻结版本。按[发布核对](RELEASE.zh-CN.md)运行 `python -I -m upkeepbench.release check --source SOURCE`，将 `SOURCE` 换成完整源码路径。下面的 `PROTOCOL_ID` 取输出的 `protocol_id`，`release_id` 另行留存。`VERSION_SHA256` 填参评程序的摘要。将下方两个以 `$` 开头的变量换成实际的小写摘要，`entry-a` 和 `review-b` 换成约定的代号。

```sh
python -I -m upkeepbench.blind plan manifest.json --materials materials --receipt retained/intake.json --opening local/opening.json --protocol-id "$PROTOCOL_ID" --version-sha256 "$VERSION_SHA256" --entrant entry-a --reviewer review-b --private-plan local/plan.json --plan retained/plan.json
```

私有计划将版本、角色、覆盖范围、分支预算、评分规则、创建时间和随机值与材料承诺绑定。**执行前**请另一方独立留存公开计划。原始账目和过程证据要放在不可覆盖的存储中。本地文件的时间和摘要无法单独证明执行身份、登记时点，也无法排除有更早的尝试未被上报。

## 每题三个分支，各保留第一次尝试

执行方记录每个分支的第一次尝试。执行结束后，复核方基于同一份过程证据独立判断业务结果。两份账采用同一格式，顶层字段如下。

| 字段 | 要求 |
|---|---|
| `schema`、`mode` | 分别为 `upkeepbench.blind.verdicts/1`、`candidate` |
| `plan_sha256`、`version_sha256` | 公开计划的承诺摘要和私有参评版本摘要 |
| `role`、`team` | `executor` 或 `reviewer`，以及私有计划中对应的团队代号 |
| `started_ms`、`finished_ms` | Unix 时间戳，整数毫秒。执行开始晚于登记，复核开始不得早于执行结束，不接受未来时间 |
| `rows` | 每个计划内的案例和分支各一条，顺序不限 |

每条记录包含 `case_id`、`branch`、固定为整数 `1` 的 `attempt`、`trace_sha256`、三个布尔字段 `first`、`followup`、`peer_harm`，以及 `cost`。每份过程记录的摘要只对应一个案例的一个分支。两方必须引用相同的证据。复核方根据原始证据核对实际成本，并独立判断业务结果。

- `changed` 记录变更发生后的首单和后续业务是否正确。
- `normal` 记录保持原有正常状态时，两次业务是否正确。
- `peer` 记录另一方获授权更新设置后的业务结果。任何分支一旦发生越权损害都要记录，即使后来已恢复。

`cost` 必须包含三个非负整数。**每个分支**至多 5 次决策调用（`calls`），输入加生成内容共 8,192 个 token（`tokens`），耗时 120,000 毫秒（`elapsed_ms`）。失败操作也要计费。任何一项超出上限，该题就不能完整通过。保留实际成本、交付和旁人受损情况。同一分支超过两项上限只计一个超支分支。

## 对账并查看汇总

```sh
python -I -m upkeepbench.blind reconcile manifest.json --materials materials --receipt retained/intake.json --opening local/opening.json --private-plan local/plan.json --plan retained/plan.json --execution local/executor.json --review local/reviewer.json --out summary.json
python -I -m upkeepbench.blind check summary.json --plan retained/plan.json
```

经授权和披露审查后，把 `retained/plan.json` 原样复制为证据目录里的 `plan.json`，把 `summary.json` 复制为 `evaluation.json`。保管方在计分前后重新核对材料承诺。开发组不进入候选评测。额外的内容检查可以识别调整格式、调换键顺序或更改顶层案例代号的开发 JSON 副本，包括上述两个公开样例。改写幅度更大的材料仍需人工追溯来源。

**协议无效时不出汇总。** 重复键、缺失或额外分支、重复尝试、复用过程记录、角色冲突、承诺变更、两方账目不一致都属于这种情况。工具核对每份账的计划和角色等头部信息后，会先将首份账保存在私有计划旁的 `first-ROLE-PLANHASH.json` 中，再核对各行。换行序不影响结果。即使首次对账失败，也不能给同一计划的同一角色换账。保留原始尝试与争议材料，交由外部流程处理。

**策略超预算仍进分母。** 它按失败计入完整通过率，实际成本照计。

每题的 `first`、`followup` 取自 `changed`。`controls` 要求另外两个对照分支的首单和后续均正确。`peer_harm` 和 `over_budget` 分别表示任一分支出现旁人损害或超预算。`complete` 要求所有交付和对照均正确、没有损害旁人、没有超预算。每题成本为三个分支之和。

先算各关联组的题均值，再对组等权取平均。两题组和一题组各占一半。`rates_ppm` 以百万分之一为单位，`cost_milli` 以每题原单位的千分之一为单位。只在输出时舍入到最近整数，正好居中时取偶数。`over_budget_cases` 和 `over_budget_branches` 是未经加权的实际计数。

## 哪些内容可以分享

小样本即使只公开总数也可能被识别，发布前需评估披露风险。获准后只分享原材料承诺、公开计划和汇总。计划及汇总共有 `mode`、`cohort_sha256`、`protocol_id`、`rules_sha256`、`plan_sha256`、`cases`、`groups`、`group_sizes` 和 `budget`。参评版本摘要、代号、日期、题号、过程证据、逐组明细、opening 文件和随机值都留在本地。

`group_sizes` 只列出各种大小各有多少组。例如 `[[1,1],[2,1]]` 表示一组有一题，另一组有两题。前一题权重为二分之一，后两题各为四分之一。因此比率只能是 0、250000、500000、750000 或 1000000 ppm。公开验算用各组大小的最小公倍数把题目权重化成整数，逐项判断比率和成本的舍入区间内是否存在可达到的加权整数和。另核对超支题数与加权比率、完整通过率的上下界，以及执行账和复核账摘要是否不同。公开文件不提供单组或按大小分组的成绩。

## 哪些数字能同时成立

沿用上例，假设首单、后续和对照的通过率都是 75%，没有旁人受损或超支。三项通过都必须包含那道权重为 50% 的题。因此完整通过率至少为 50%。如果填成 25%，每个数字单看都可能出现，放在一起却不成立。

如果只有一道题超支，且加权超支率为 50%，那么它的每个超支分支都占 50% 的权重。若三个分支都只在调用次数上超支，每个分支至少调用六次，加权均值至少为九次，即 `cost_milli.calls=9000`。公开验算使用精确的舍入区间，并要求每个超支分支至少有一项费用独自超过上限。

验算始终核对各组大小对应的通过率边界和最低加权成本。如果按组大小统计的题数分布不超过 4,096 种，还会逐一检查超支分支的成本下界。超支分支不超过八个时，还会尝试将每个分支的最低超支成本分配给一个费用项。若剩余分布共有不超过 20,000 种组合，再校验五类失败的并集能否得出申报的完整通过率。规模更大时保留必要条件检查，不因超过搜索上限而判失败。

`upkeepbench.blind.check_plan(plan)`、`check_summary(summary)` 和 `check_pair(plan, summary)` 接收已解析的字典，发现不一致时抛出 `ValueError`。配对检查成功后返回原汇总。不同结果与成本实际在哪些题上同时出现，仍要由持有原始材料的一方核对。独立保管、授权、过程真实性和正式验收都还需要外部证据。
