# 一个历史故障，怎样变成可复跑的评测

[中文首页](../README.zh-CN.md) · [英文实验说明](../studies/incidents-v0.12/README.md) · [输入与判定条件](../upkeepbench/incidents/cases/) · [逐项观测](../studies/incidents-v0.12/ledger.json)

个人助手攒了六条记录，只整理完前两条。存储设置要求保留最近两条。现在压缩历史，第三、四条还能找回来吗？

[这次 Nanobot 修复](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f)提供了一组可核验的答案。旧版本只留下第五、六条，新版本保留了第三至六条。把“已整理到哪一条”从 2 改成 5 后，两版都只保留最后两条。一直关闭压缩也会在第二组出错。

## 先看原始结果

从仓库根目录运行，Python 3.10 及以上即可，无需联网或模型密钥。

```sh
python -m upkeepbench.incidents demo
python -m upkeepbench.incidents check
python scripts/incidents_report.py runs/incidents.html
```

打开生成的 HTML，按项目、修复或输入类型筛选。选择 `nano-memory` 可以看到保留了哪些序号、重启后还有哪些待处理文本、长期记忆是否被误改，以及下一条记录的序号。需要重新生成时请换一个输出文件名。

### 每组变更都要过两关

1. 故障输入在旧版必须精确复现指定的错误字段和值，修复后必须与正确结果完全一致。碰巧报了另一个错，不能算复现。
2. 健康输入在修复前后必须保持正确。有的对照要求保留用户修改，有的要求拒绝有歧义的编辑，另一些要求照常清理。

| 项目 | 变更数 | 故障输入 | 健康对照 | 实际核验范围 |
|---|---:|---:|---:|---|
| Hermes Agent | 4 | 6 | 6 | 中断后技能恢复、自建技能归属、周期任务状态、精确编辑记忆 |
| OpenClaw | 3 | 3 | 7 | Unicode 检索、会话清理计划、语音配置迁移 |
| Nanobot | 3 | 3 | 4 | 待整理历史、重启后的任务时间、触发器读取 |
| Mem0 | 2 | 2 | 3 | SQLite 历史重置、迁移 |
| memU | 2 | 2 | 3 | 技能重名与索引分段的写入计划 |
| OpenAI Agents SDK | 1 | 1 | 1 | 中断写入、释放锁、后续提交和另一会话 |
| **合计** | **15** | **17** | **24** | **两版共 82 条观测** |

17 个故障输入都在旧版出现了指定症状，在修复版恢复正常。24 个健康输入在两版都符合预期。把任务提交顺序倒过来再跑，82 条输出全部相同。

这里按已知修复选取案例，整理样例和故障特征时看过前后版本。这个结果说明这些用例能区分指定变更，不代表 Agent 能自主修好 15 个问题，也不能用来推断项目的故障率。一个变更下的多条输入有关联。合计数不能当作独立样本量。

## 在自己的版本上复跑

需要支持 Linux/amd64 的 Docker。`images` 打印两条拉取命令，执行所需语言对应的命令即可。接着获取锁定的上游源码，断网也可以执行后两步。

```sh
python -m upkeepbench.incidents images
python -m upkeepbench.incidents fetch --id nano-memory
python -m upkeepbench.incidents rerun --id nano-memory
python -m upkeepbench.incidents rerun --id nano-memory --reverse
```

省略 `--id` 可复跑全部变更。若本地已有两个完整提交，可用 `fetch --id nano-memory --checkout ../nanobot`。初始面板共核对 122 份按版本和路径区分的源码，逐份比对长度和 SHA-256。每次运行使用新容器，不挂载宿主目录，上游模块只收到输入和运行所需代码。容器内部缺少依赖、无法启动或输出不完整时，历史复跑会中止。

检查另一个提交，传入仓库路径和完整的 Git 提交号。下面使用 Nanobot 的修复提交。

```sh
python -m upkeepbench.incidents compare --id nano-memory --checkout ../nanobot --revision 7fd28c9f061a3f8d57ccc1b173588e136224321f --out runs/candidate.json
python -m upkeepbench.incidents inspect runs/candidate.json
```

只读提交里的文件，工作区中未提交的修改不参与比较。退出码 0 表示所有预期都满足，1 表示拿到了不同的行为结果，2 表示执行或证据不完整。后一种情况先查文件、接口和依赖。可以重复使用 `--id` 检查同一项目的多组变更。

## 换到后续版本，旧用例还能用吗

2026 年 12 月 26 日先为六个项目各选定一次默认分支提交，再在这些提交上用原输入逐个重跑。

- 15 组中有 4 组直接跑完。10 个输入中有 9 个仍符合旧预期。其中文件内容与修复版完全相同的有一组。
- 初次跑不完的 11 组中，补充或调整同版依赖后有 8 组可以复跑，新增 21 条观测均符合预期。原探针、用户输入和判定条件保持不变。
- 还有 3 组共 10 个输入没有可比较的结果。OpenClaw 两处入口的调用方式变了，Hermes 定时任务保存需要更完整的配置环境。

[初次尝试和适配后的结果](../studies/incidents-v0.12/snapshot.json)分别保留。离线可用 `python -m upkeepbench.incidents snapshot check` 核对。如需重新执行，先运行 `snapshot fetch` ，再运行 `snapshot rerun --workers 3`。用 `compare --adapted` 可在支持的案例上启用[后续依赖清单](../upkeepbench/incidents/adapters/snapshot.json)。

**最值得看的恰好是那一条差异。** 在 [Mem0 早期调用方式](https://github.com/mem0ai/mem0/blob/3f2d5bee34379a6a4a5db37d19c4c5b37f376a14/mem0/memory/main.py#L588-L598)下，清空历史后继续用同一个存储对象写入是合理要求。更新的版本上，这种写法又失效了。对照组重新打开数据库后仍可写入。核对[后来的变更](https://github.com/mem0ai/mem0/pull/5541)发现，[上层调用方](https://github.com/mem0ai/mem0/blob/01e71093f862b7a76d83384433f7be3a955da06e/mem0/memory/main.py#L2155-L2157)已经负责关闭旧对象并新建实例，[存储层用例](https://github.com/mem0ai/mem0/blob/01e71093f862b7a76d83384433f7be3a955da06e/tests/memory/test_storage.py#L284-L301)也明确要求旧表被删除。原探针能提醒依赖旧约定的集成方改代码。仅凭这条差异，无法断定新版公开接口有故障。
