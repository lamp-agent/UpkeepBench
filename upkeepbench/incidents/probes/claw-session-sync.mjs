import { readFileSync } from "node:fs";
import { shouldSyncSessionsForReindex } from "/tmp/src/extensions/memory-core/src/memory/manager-session-reindex.ts";
import * as state from "/tmp/src/extensions/memory-core/src/memory/manager-session-sync-state.ts";

const input = JSON.parse(readFileSync(0, "utf8"));
// Both APIs scan the same local metadata. The older one returns only a list.
const scan = state.resolveMemorySessionStartupState ?? state.resolveMemorySessionStartupDirtyFiles;
const result = scan({ files: input.live, existingRows: input.index });
const sessionsDirtyFiles = new Set(Array.isArray(result) ? result : result.dirtyFiles);
const needsFullReindex = input.rebuild;
const admitted = shouldSyncSessionsForReindex({
  hasSessionSource: true,
  sessionsDirty: sessionsDirtyFiles.size > 0 || result.hasStaleIndexedPaths === true,
  dirtySessionFileCount: sessionsDirtyFiles.size,
  sync: { reason: input.reason },
  needsFullReindex,
});

const plan = state.resolveMemorySessionSyncPlan({
  needsFullReindex,
  files: input.live.map((file) => file.absPath),
  targetSessionFiles: null,
  sessionsDirtyFiles,
  existingRows: input.index,
  sessionPathForFile: (path) => path,
});

console.log(JSON.stringify({
  sync_allowed: admitted,
  reindex_all: admitted && plan.indexAll,
  changed_paths: [...sessionsDirtyFiles],
  active_paths: [...plan.activePaths],
  cached_hashes: [...plan.existingHashes.values()],
}));
