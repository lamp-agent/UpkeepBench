# Checking OpenClaw after the search and session interfaces changed

[UpkeepBench](../README.md) · [中文](CLAW-CHECK.zh-CN.md) · [Earlier comparison](../studies/incidents-v0.12/README.md) · [Raw observations and shared fields](../studies/fieldchecks/openclaw/observations.json)

Can a search still find all four spellings of two names? Will an obsolete session entry prompt a sync when its surviving neighbor is untouched? At [OpenClaw dcfc3d72](https://github.com/openclaw/openclaw/commit/dcfc3d72edac5a91743e8591ec6020678b62db1e) the old search entry point was gone and a manager method had replaced the standalone session decision. The [original snapshot](../studies/incidents-v0.12/snapshot.json) preserves the two incomplete runs. Here we carry the same seven inputs through the later entry points and report the fields that still have a direct counterpart.

| Original input | Observed at dcfc3d72 |
|---|---|
| Two names written in several Unicode forms | Rows 1–4 match. Disabling canonical alternatives returns row 1 alone. |
| Plain words | Both searches return only row 5. All six notes remain intact. |
| Indexed session disappeared | Start a sync, without requesting a full rebuild. No live file is marked changed. |
| Unchanged live session | Skip the sync. |
| Edited live session at startup | Admit a sync and mark the edited file. |
| Same edit during a watch event | Mark the edited file and decline a sync on this call. |
| Explicit rebuild | Admit a full rebuild. |

All seven projections match the earlier fixed fields. These are two previously studied changes in one project. The new observations carry no weight as additional independent incidents.

## Inspect and rerun

From the repository root, Python 3.10 or newer can verify the archive offline.

```sh
python -m upkeepbench.fieldchecks.openclaw check
```

For a fresh run, we used Node 26.15.1 with SQLite 3.54.1. Fetch the [eight pinned files](../studies/fieldchecks/openclaw/sources.json) once. Repeat in either order without a network connection.

```sh
python -m upkeepbench.fieldchecks.openclaw fetch
python -m upkeepbench.fieldchecks.openclaw rerun
python -m upkeepbench.fieldchecks.openclaw rerun --reverse
```

With a local clone containing that revision, use `rerun --checkout ../openclaw`. The command reads the pinned tree and ignores working files. It looks for missing blobs in the verified cache. A complete local copy can skip `fetch`. The default cache is `runs/v19-openclaw/cache`. Each case uses a fresh Node process with permissions restricted and only the verified modules and synthetic inputs supplied on stdin. Replay checks raw observations as well as the projected values. A changed contract, incomplete run or mismatch returns exit code 2.

## What each check exercises

**Text search.** The [body-search call](https://github.com/openclaw/openclaw/blob/dcfc3d72edac5a91743e8591ec6020678b62db1e/extensions/memory-core/src/memory/manager-search.ts) enables canonical variants. The runner extracts this planning statement and the [SQLite literal renderer](https://github.com/openclaw/openclaw/blob/dcfc3d72edac5a91743e8591ec6020678b62db1e/src/infra/database-engine/sqlite-full-text.ts) from the pinned files. It loads the query planner and its string helpers, binds the resulting parameter to an in-memory SQLite FTS5 trigram index and reads back the [original notes](../upkeepbench/incidents/cases/claw-keyword-recall.json). The second search turns off one flag. Ranking, short tokens, expansion, fallback and embeddings are outside this comparison.

**Session sync.** The [manager](https://github.com/openclaw/openclaw/blob/dcfc3d72edac5a91743e8591ec6020678b62db1e/extensions/memory-core/src/memory/manager-session-sync-ops.ts) runs `markSessionStartupCatchupDirtyFiles` and `shouldSyncSessions`. The [old inputs](../upkeepbench/incidents/cases/claw-session-sync.json) supply live file metadata and index rows. The [driver](../upkeepbench/fieldchecks/openclaw/probe.mjs) substitutes those reads, a minimal base class and a small task runner. It keeps the targeted-sync predicate and skips the unrelated queue class. The sync planner now returns rows. The projection reads their ordered hashes and counts a full rebuild only when the manager admits the sync. The check ends at the plan, before any deletion or reindexing.
