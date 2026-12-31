// Called by the Python runner after all upstream file digests have matched.
// Every case runs alone. No host path, account, index or transcript is opened.
import { readFileSync } from "node:fs";
import { registerHooks, stripTypeScriptTypes } from "node:module";
import { DatabaseSync } from "node:sqlite";
import { isDeepStrictEqual } from "node:util";

const { sources, input, incident } = JSON.parse(readFileSync(0, "utf8"));
const modules = new Map();
const sdk = "openclaw/plugin-sdk/";
const memory = "extensions/memory-core/src/memory/";

function part(source, start, end) {
  const i = source.indexOf(start);
  const j = source.indexOf(end, i + start.length);
  if (i < 0 || j < 0 || j === i) throw Error("missing upstream block");
  return source.slice(i, j);
}

function add(name, source) {
  if (modules.has(name)) throw Error("duplicate import");
  modules.set(name, source);
}

registerHooks({
  resolve(name) {
    if (!modules.has(name)) throw Error("unlisted import " + name);
    return { url: "fixture:" + name, shortCircuit: true };
  },
  load(url) {
    const body = modules.get(url.slice("fixture:".length));
    if (!url.startsWith("fixture:") || !body) throw Error("unlisted source");
    return { format: "module", source: stripTypeScriptTypes(body), shortCircuit: true };
  },
});

async function recall() {
  const core = "packages/normalization-core/src/";
  add("./string-coerce.js", sources[core + "string-coerce.ts"]);
  add(sdk + "string-coerce-runtime", sources[core + "string-normalization.ts"]);
  add(sdk + "memory-core-host-engine-knn", unused("extractKeywords"));
  add("./keyword-query.js", sources[memory + "keyword-query.ts"]);

  // Take the planning statement from the body-search entry point, keeping the
  // upstream choice of flags. Expose only the SQLite compiler's pure renderer.
  const bodySearch = sources[memory + "manager-search.ts"].split("export async function searchKeyword(")[1];
  const plan = part(bodySearch, "const plan = planKeywordSearch({", "if (!plan.matchQuery");
  add("body", 'import { planKeywordSearch } from "./keyword-query.js";' +
    'export function planForBody(params) {' + plan + 'return plan; }');
  const sqlite = sources["src/infra/database-engine/sqlite-full-text.ts"];
  add("literal", "export " + part(sqlite, "function literalQuery(", "export function bindSqliteFullText("));
  const { planForBody } = await import("body");
  const { planKeywordSearch } = await import("./keyword-query.js");
  const { literalQuery } = await import("literal");

  const db = new DatabaseSync(":memory:");
  try {
    db.exec("CREATE VIRTUAL TABLE notes USING fts5(body, tokenize='trigram')");
    const insert = db.prepare("INSERT INTO notes(body) VALUES (?)");
    for (const text of input.notes) insert.run(text);
    function search({ matchQuery, substringTerms }) {
      if (!matchQuery || substringTerms.length) throw Error("outside trigram-only comparison");
      const match = literalQuery(matchQuery);
      const hits = db.prepare("SELECT rowid FROM notes WHERE notes MATCH ? ORDER BY rowid").all(match);
      const texts = db.prepare("SELECT body FROM notes ORDER BY rowid").all().map(row => row.body);
      return { query: matchQuery, match, rows: hits.map(row => row.rowid), intact: isDeepStrictEqual(texts, input.notes) };
    }
    const params = { query: input.query, ftsTokenizer: "trigram" };
    return {
      body: search(planForBody(params)),
      without_variants: search(planKeywordSearch({ ...params, canonicalVariants: false })),
    };
  } finally {
    db.close();
  }
}

// Imports outside the measured path must fail if the probe accidentally calls them.
function unused(...names) {
  return names.map(name => "export function " + name + "() { throw Error('inactive import'); }").join("\n");
}

async function sessions() {
  add("./manager-session-sync-state.js", sources[memory + "manager-session-sync-state.ts"]);
  add("./manager-session-sync-ops.js", sources[memory + "manager-session-sync-ops.ts"]);
  const control = sources[memory + "manager-sync-control.ts"];
  // The unrelated target queue uses a constructor parameter property that
  // Node's type eraser cannot parse. Retain all exports used by the manager.
  add("./manager-sync-control.js", part(control, "export class MemoryBackground", "export class MemoryTargeted") +
    control.slice(control.indexOf("export function memorySessionSyncTargetKey(")));
  add(sdk + "session-key-runtime", unused("isCronRunSessionKey", "isDreamingNarrativeSessionStoreKey"));
  add("../active-memory-recall-session.js", unused("isActiveMemoryRecallSession"));
  add("../memory-entry-origins.js", unused("findForgottenMemorySessionIds"));
  add("./manager-source-state.js", unused("inspectMemorySourceState"));
  add(sdk + "error-runtime", unused("formatErrorMessage"));
  add(sdk + "routing", unused("normalizeAgentId"));
  add(sdk + "memory-core-host-engine-foundation",
    "export function createSubsystemLogger(){ return {}; }\n" +
    unused("onInternalSessionTranscriptUpdate", "observeAgentRunActivity"));
  add(sdk + "memory-core-host-engine-sessions",
    unused("streamSessionEntries", "listSessionTranscriptCorpusEntriesForAgent",
      "sessionPathForFile", "sessionPathForSessionIdentity", "statSessionEntrySync"));
  add(sdk + "memory-core-host-engine-storage",
    "export function runWithConcurrency(tasks){ return Promise.all(tasks.map(fn => fn())); }\n" +
    unused("isFileMissingError"));
  add("./manager-cpu-worker-runtime.js",
    "export function readMemoryTranscriptStatsInWorker(rows){if(rows.length) throw Error('transcript'); return [];}");
  add("./manager-watch-ops.js", "export class MemoryManagerWatchOps {}");
  add("node:path", "export default {};");
  add("node:fs/promises", "export default {stat: file => globalThis.fixtureStat(file)};");

  const { MemoryManagerSessionSyncOps } = await import("./manager-session-sync-ops.js");
  const { resolveMemorySessionStartupState, resolveMemorySessionSyncPlan } =
    await import("./manager-session-sync-state.js");
  const live = new Map(input.live.map(row => [row.absPath, row]));
  globalThis.fixtureStat = file => ({...live.get(file), isFile: () => true});
  const manager = Object.assign(new MemoryManagerSessionSyncOps(), {
    sources: new Set(["sessions"]),
    database: {readSourceState: ({source}) => {
      if (source !== "sessions") throw Error("wrong index");
      return structuredClone(input.index);
    }},
    sessionsDirtyFiles: new Set(),
    sessionsDirty: false,
    sessionsFullRetryDirty: false,
    sessionsReconcileDirty: false,
    closed: false,
    listSessionCorpusEntries: () => input.live.map(row => ({sessionFile: row.absPath})),
    sessionPathForCorpusEntry: entry => live.get(entry.sessionFile).path,
    getIndexConcurrency: () => 1,
  });
  const scan = resolveMemorySessionStartupState({ files: input.live, existingRows: input.index });
  const changed = await manager.markSessionStartupCatchupDirtyFiles();
  if (!isDeepStrictEqual(changed, scan.dirtyFiles) ||
      !isDeepStrictEqual(changed, [...manager.sessionsDirtyFiles])) throw Error("startup scan disagrees");
  const admitted = manager.shouldSyncSessions({ reason: input.reason }, input.rebuild);
  const plan = resolveMemorySessionSyncPlan({
    needsFullReindex: input.rebuild,
    files: [...live.keys()],
    existingRows: input.index,
    targetSessionFiles: null,
    sessionPathForFile: file => live.get(file).path,
  });
  return {
    scan,
    dirty: manager.sessionsDirty,
    reconcile: manager.sessionsReconcileDirty,
    admitted,
    plan: { ...plan, activePaths: [...plan.activePaths] },
  };
}

if (!process.permission || ["fs.read", "fs.write", "child", "net"].some(k => process.permission.has(k))) {
  throw Error("expected a restricted child");
}
let observation;
if (incident === "claw-keyword-recall") observation = await recall();
else if (incident === "claw-session-sync") observation = await sessions();
else throw Error("unknown incident");
process.stdout.write(JSON.stringify({
  runtime: { node: process.versions.node, sqlite: process.versions.sqlite },
  observation,
}));
