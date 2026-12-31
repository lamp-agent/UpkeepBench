# OpenClaw 换了接口，旧故障还能复验吗？

[项目首页](../README.zh-CN.md) · [English](CLAW-CHECK.md) · [历史故障实测](INCIDENTS.zh-CN.md) · [原始观测和共有字段](../studies/fieldchecks/openclaw/observations.json)

在 [OpenClaw dcfc3d72](https://github.com/openclaw/openclaw/commit/dcfc3d72edac5a91743e8591ec6020678b62db1e) 上，关键词搜索已经改用结构化查询，原本独立的会话同步判断也移入了管理器。旧入口无法完成这两组检查，[原始快照](../studies/incidents-v0.12/snapshot.json)保留了当时的结果。这次沿用同一提交、同一批输入，换用新入口，逐项核对含义一致的字段。

| 原输入 | 新入口的行为 |
|---|---|
| 两个名字分别使用不同的 Unicode 写法 | 命中第 1 至 4 条。只关闭等价写法扩展，就只命中第 1 条。 |
| 普通英文词组 | 两次都只命中第 5 条。六条笔记的内容都保持原样。 |
| 已建索引的会话消失 | 允许同步，无需全量重建。仍在的文件都没有标为已修改。 |
| 会话保持原样 | 跳过同步。 |
| 启动时发现文件被改动 | 记录改动并允许同步。 |
| 文件监听期间发现相同改动 | 仍记录改动，本次调用不启动同步。 |
| 明确要求重建 | 允许全量重建。 |

两条故障输入和五条正常对照的共有字段都与早期修复版相符。七条输入来自同一项目的两处已知变更，独立故障样本数保持不变。

## 查看结果与重跑

在仓库根目录用 Python 3.10 或更高版本执行，可离线复核已有记录。

```sh
python -m upkeepbench.fieldchecks.openclaw check
```

重新运行时，本次使用 Node 26.15.1 和内置的 SQLite 3.54.1。首次下载[锁定的八份源码](../studies/fieldchecks/openclaw/sources.json)，之后可断网按正序或逆序复跑。

```sh
python -m upkeepbench.fieldchecks.openclaw fetch
python -m upkeepbench.fieldchecks.openclaw rerun
python -m upkeepbench.fieldchecks.openclaw rerun --reverse
```

若本地已有该提交，用 `rerun --checkout ../openclaw` 直接读取指定版本的 Git 对象。未提交的修改不参与。缺少的对象会到默认缓存 `runs/v19-openclaw/cache` 里按摘要核验。源码完整时可以跳过 `fetch`。每条输入都在新的 Node 进程里执行，限制文件、网络和子进程权限，通过标准输入传入已核验的源码和合成数据。重跑同时核对原始观测和共有字段。协议变化、运行不完整或结果不符时返回退出码 2。

## 具体测到了哪里

**关键词搜索。** [正文搜索入口](https://github.com/openclaw/openclaw/blob/dcfc3d72edac5a91743e8591ec6020678b62db1e/extensions/memory-core/src/memory/manager-search.ts)会开启等价写法扩展。程序从锁定的文件中提取这条查询规划语句和 [SQLite 查询转换函数](https://github.com/openclaw/openclaw/blob/dcfc3d72edac5a91743e8591ec6020678b62db1e/src/infra/database-engine/sqlite-full-text.ts)，加载同版查询规划与字符串处理模块。在内存中的 SQLite FTS5 三元组索引上执行匹配，再读回[六条原始笔记](../upkeepbench/incidents/cases/claw-keyword-recall.json)逐条核对。第二次查询只改一个开关。排序、短词、关键词扩展、回退查询及向量检索均在本次范围之外。

**会话同步。** [管理器](https://github.com/openclaw/openclaw/blob/dcfc3d72edac5a91743e8591ec6020678b62db1e/extensions/memory-core/src/memory/manager-session-sync-ops.ts)实际执行 `markSessionStartupCatchupDirtyFiles` 和 `shouldSyncSessions`。[复跑程序](../upkeepbench/fieldchecks/openclaw/probe.mjs)用[原始输入](../upkeepbench/incidents/cases/claw-session-sync.json)提供文件元数据和索引行，并替代外围基类和任务调度。定向同步的判断沿用原函数，跳过无关的排队类。新版计划直接返回索引行，核对时从中按顺序读取哈希值。管理器同意同步且计划要求全部重建时，才记作全量重建。观测止于同步计划，没有执行删除和重建。
