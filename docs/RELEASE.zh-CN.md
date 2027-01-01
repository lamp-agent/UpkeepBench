# 如何核对一个版本

[项目主页](../README.zh-CN.md) · [English](RELEASE.md) · [复现实验](REPRODUCTION.zh-CN.md) · [案例收集](INTAKE.zh-CN.md) · [盲测对账](BLIND.zh-CN.md) · [回访](VALIDATION.zh-CN.md)

开发版公开了题目、答案、评分程序和实验记录。任何人都可以核对文件、重跑对照。判断是否可以发布 v1.0 还需要项目外团队复现、独立保管的未公开案例、材料使用授权和真实维护事件的回访结果。

## 0.23.0.dev2 的变化

这一版同时核对盲测的多项通过率和分支成本，检查标签缺失时综合风险与分项风险是否可能并存，也会发现重跑期间发生的审阅材料变化。全局 `protocol_id` 随之更新，请用对应安装包重新生成收据。旧收据连同[原版源码](https://github.com/lamp-agent/UpkeepBench/tree/f075cb8518fd76e8c40da239f4258293025534ec)一起保存。

[发票](../studies/native-v0.15/DESIGN.md)、[服务订单](../studies/autonomy-v0.16/DESIGN.md)和[周报](../studies/joint-v0.20/DESIGN.md)仍沿用各自的实验标识、提示词、预算、题目和评分规则。已有模型记录按对应实验的标识核对。

## 核对代码与公开材料

从可信来源取得确定的 Git 提交或源码归档。在根目录用 Python 3.10 或更高版本执行以下命令。

```sh
python -m upkeepbench.release check --source .
python -m upkeepbench.release status --source .
python -m upkeepbench.release status --source . --require-evidence
```

第一条对照[发布清单](../upkeepbench/release/protocol.json)重算文件摘要。第二条列出还缺的证据。只有公开仓库时，第三条会按设计返回 **1**。文件不符或无法读取时返回 **2**。如果安装了 wheel，可以在其他目录用 `python -I -m upkeepbench.release check` 检查安装包，再加 `--source 源码目录` 核对交付的完整材料。安装包不包含研究归档与审阅记录。

| 标识 | 变更范围 |
|---|---|
| `protocol_id` | 安装包内的 Python 程序、任务、工具、依赖清单和校准数据。发布工具与包版本声明单列。评分器、模型接口或任务服务发生变化会改变这个标识。 |
| `release_id` | 整份发布清单，包含实际版本、发布工具、公开证据、示例、插图、测试、CI 和文档。清单文件本身不参与计算。 |
| 各实验标识 | 当时采集数据所用的任务与推理接口。后续增加实验时，旧实验仍然保留各自的设计和标识。 |

文本统一按 LF 换行计算，二进制图按原始字节计算。临时结果、个人环境与私有记录保存在清单所列目录之外。仓库级校验还会比较 Git 跟踪的文件。摘要可以发现与指定副本的差异，基准提交和预期标识仍需从可信来源取得。

提交修订时，先暂存准备公开的文件。用 `python scripts/protocol_lock.py --out runs/proposed.json` 生成候选清单，审阅文件范围与差异，确认后将它放到 `upkeepbench/release/protocol.json`。暂存新清单并执行 `python scripts/protocol_lock.py --check`。保留旧提交中的清单。评测规则改变时，应另定实验设计，重采受影响的数据，并把协议变动与单纯补充文档或证据分开记录。

## 用公开材料演练一次交接

按[复现指南](REPRODUCTION.zh-CN.md)安装对应的 wheel。在源码根目录，用该虚拟环境的解释器运行以下命令。解压离线包后也可以直接按 `START.md` 的路径运行。

```sh
python -I scripts/rehearse_handoff.py
```

脚本先检查安装与源码是否匹配，再在临时目录生成一份本机复现收据、三份公开案例演练文件和两份构造回访文件。若已有同一版本的本机复现收据，可添加 `--receipt 文件路径`，发布工具仍会重跑五项检查。所有临时材料在结束时清理。过程无需模型、网络、私人案例或外部审阅记录。

**演练成功时，脚本返回 0，内部发布检查返回 1。** 输出的 `mode` 是 `local_rehearsal`，`state` 是 `evidence_missing`。公开题仍是演练，构造事件仍是计算样例，审阅索引缺失。`receipt_replayed` 只表示本机复跑与收据一致。谁实际执行、是否独立仍要由审阅者核实。演练不生成 `review.json`。

## 固定送审的构建

在首次正式登记前，留存候选提交、源码与离线包、包版本、`protocol_id`、`release_id` 和压缩包摘要。RC1、RC2 使用这同一份构建，阶段名称不要求改动版本号。

复现和回访核对精确包版本，评测协议相同也不能直接更换包版本。换版后保留旧证据及对应构建，重新复现。需要新版本的回访证据时，必须在观察结果之前重新登记，不能事后修改旧预测。即使只更新文档，`release_id` 也会改变，需重新核对审阅索引的适用范围。

## 在私有目录整理证据

持有人在公开仓库外操作，连汇总数据也要先评估披露风险。授权书、原题、随机数、开启文件、私有计划、逐条记录与执行过程由各自的负责人保管。下面的专用目录只接受批准使用的 JSON 摘要，每个文件最多 1 MiB。

| 文件 | 需要的记录 |
|---|---|
| `reproduction.json` | 项目外操作者按[独立安装步骤](REPRODUCTION.zh-CN.md)生成的收据。工具会另跑五项检查，核对实测值、评测协议和包版本。 |
| `inventory.json` | 提前留存的[案例清单承诺](INTAKE.zh-CN.md)，同时含有开发组和候选组，且没有待排除的组。 |
| `plan.json` 和 `evaluation.json` | 事前留存的公开计划与[盲测对账汇总](BLIND.zh-CN.md)。两者须覆盖同一批候选组、同一评测协议、规则和预算。正式评估使用 `candidate` 模式。公开示例有单独的演练标识。 |
| `forecast.json` 和 `followup.json` | 本协议、本版本下的[预测收据与回访汇总](VALIDATION.zh-CN.md)，须为 `followup`，并有实际观察到的复合终点配对。构造示例或复合终点没有任何可配对的观察值时，该项保持待补。 |

文件可以逐步到齐。每一类资料收全后再核对，未齐的类别标为待补。回访可以使用另一批获授权的事件。审阅者须交代队列重叠、失访、样本选择、相关性与结论范围。单个配对能验证文件之间的对应关系，判断分数能否预测实际故障还需要足够的来源和数据。

## 形成审阅索引

另行保管以下四项原始记录。在证据目录之外准备 `references.json`，其中只包含下表四个字段。每个值是对应记录的 SHA-256，使用 64 个小写十六进制字符。

| 字段 | 审阅时需要回答的问题 |
|---|---|
| `independent_execution` | 谁安装、执行了指定代码？是否独立于开发团队？原始收据、重跑差异和分享许可在哪里？ |
| `custody_and_exposure` | 谁保管未公开案例？与开发数据有多少重叠？参评者见过什么？何时登记、提交、运行？尝试次数、预算和复核分歧如何处理？ |
| `rights_and_redaction` | 各来源允许怎么使用和留存？敏感字段如何去除？小样本是否仍能识别个人？允许公开到什么程度？ |
| `outcome_review` | 预测在何时确定？何时回访？观察者如何在不看预测的情况下判定结果？失访和不确定性对结论有什么影响？ |

从已安装的包执行以下命令。将 `SOURCE` 和 `PACKET` 分别换成源码目录、专用证据目录。

```sh
python -I -m upkeepbench.release index --source SOURCE --packet PACKET --references references.json
python -I -m upkeepbench.release status --source SOURCE --packet PACKET --require-evidence
```

`status` 和 `index` 在重跑实验前后核对收据内容。生成索引前还要再次核对四项审阅记录的摘要。如果材料在复核期间有变化，保留对应版本，再对同一版本的整套资料重新执行核对。

`index` 核对六份收据后新建 `review.json`。它绑定两种清单标识、六份解析后的文档摘要和四项外部记录摘要，拒绝覆盖旧索引。返回 **0** 且状态为 `human_review_required` 时，材料已可以一起审阅。所有命令均在本地运行，没有批准、上传或发布功能。能查看原始记录的负责人还需核实身份、先后次序、授权和证据充分性。若效果不明确或没有观察到优势，就公开该结果并相应收窄结论。
