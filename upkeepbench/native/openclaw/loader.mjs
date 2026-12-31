// Linked into the worker before launch. All upstream source bytes arrive via stdin.
// No npm package resolution. Unsupported features throw if the loop reaches them.
function linkSources(sources) {
  const agent = "src/agents/", tools = agent + "sessions/tools/";
  const shim = (name, source) => { sources[name] = source; };
  function disabled(...names) {
    return names.map(name =>
      "export function " + name + "(){throw Error('outside this panel: " + name + "')}"
    ).join("\n");
  }
  const codec = agent + "sessions/session-manager-codec.ts";
  const offset = sources[codec].indexOf("export function normalizeLoadedFileEntry(");
  if (offset < 0) throw Error("unknown transcript codec");
  sources[codec] = 'import {isRecord} from "@openclaw/normalization-core/record-coerce";\n' +
    sources[codec].slice(offset);

  shim("@openclaw/ai/diagnostics", "export const isResponsesOutputLimitToolCallError=()=>false");
  shim("@openclaw/ai/transports", disabled("createEmptyTransportUsage"));
  shim("@openclaw/ai/internal/shared", [
    "export const prepareSystemPrompt = prompt => prompt;",
    "const key = Symbol('observer');",
    "export const providerToolResultObserver = {get: c=>c[key],",
    " set(c, fn) { c[key]=fn; return c; }};",
  ].join("\n"));
  shim("@openclaw/llm-core", [
    'export * from "@openclaw/llm-core/types";',
    "export const resolveClaudeFable5ModelIdentity=()=>false,",
    " resolveClaudeOpus5ModelIdentity=()=>false, resolveClaudeSonnet5ModelIdentity=()=>false;",
    disabled("appendTextDeltaToAssistantMessage"),
  ].join("\n"));
  // A closed set of plain-text file operations takes the place of TypeBox.
  shim("@openclaw/llm-core/validation", [
    validateToolArguments.toString().replace("function ", "export function "),
    disabled("validateToolCall"),
  ].join("\n"));
  shim("src/logger.ts", disabled("logWarn"));
  shim("src/infra/abort-signal.ts", "export const racePromiseWithAbortSignal=fn=>fn()");
  shim("src/infra/errors.ts", [
    'export const isMissingPathError=e=>e?.code==="ENOENT",',
    " hasErrnoCode=(e,code)=>e?.code===code, toErrorObject=e=>e;",
  ].join("\n"));
  shim("src/infra/windows-encoding.ts", "export const createWindowsTextFileDecoder=()=>new TextDecoder()");
  shim(agent+"tools/tool-results.ts",
    'export const textResult=(text,details)=>({content:[{type:"text",text}],details})');
  shim(agent+"knowledge-memory-scribe.ts", "export const memoryReadSourceCapture={getStore:()=>undefined}");
  shim(agent+"retry-missing-file.ts", "export const retryMissingFileAfterEarlierCalls=fn=>fn()");
  shim(agent+"tool-result-limits.ts", "export const toolResultFitsBudget=text=>text.length<1024");
  shim(agent+"code-mode-control-tools.ts", "export function copyCodeModeControlToolIdentity(){}");
  shim(agent+"tool-operation-identity.ts", "export function copyToolPolicyNames(){}");
  shim(agent+"tool-replay-safety.ts",
    "export function copyAgentToolReplaySafety(){} export const bindAgentToolReplaySafety=x=>x;");
  shim(tools+"file-mutation-queue.ts", [
    "export const resolveFileMutationQueueKey=p=>p,",
    " withFileMutationQueueKeyResolution=async(p,fn)=>{ await p; return fn() },",
    " withFileMutationQueueKeysResolution=withFileMutationQueueKeyResolution;",
  ].join("\n"));
  shim(tools+"file-tool-planning.ts", "export const planFileWriteDiff=async()=>({})");
  shim(tools+"path-utils.ts", [
    'import {resolve} from "node:path";',
    "export const resolveToCwd=(file,cwd)=>resolve(cwd,file), resolveLocalPathToCwd=resolveToCwd,",
    " getReadQueuePaths=p=>[p],",
    ' selectReadPath=async(p,access)=>{await access(p);return {kind:"exact"}};',
  ].join("\n"));
  shim(tools+"read-audio.ts", "export const classifyReadAttachment=()=>undefined;\n"+disabled("hasAudioSamples"));
  shim(tools+"tool-schemas.ts",
    "export const readToolInputSchema={}, readToolOutputSchema={}, writeSchema={}, WriteToolOutputSchema={};");
  // Imports of inactive display, media, alternate file readers and truncation paths.
  const unused = {
    "@openclaw/fs-safe/errors": "FsSafeError",
    "@openclaw/media-core/constants": "isNativeAudioMime MAX_AUDIO_BYTES",
    "src/infra/home-display.ts": "shortenPathWithHome",
    "src/media/media-reference.ts": "classifyMediaReferenceSource normalizeMediaReferenceSource resolveMediaReferenceLocalPath",
    "src/shared/ignore-rules.ts": "normalizeNativePathSeparators",
    "src/shared/levenshtein-distance.ts": "levenshteinDistance",
    "src/skills/runtime/resource-root.ts": "openSkillReadRoot",
    "src/skills/skill-read-error.ts": "SKILL_READ_CHANGED_MESSAGE",
    "src/utils/utf8-truncate.ts": "truncateUtf8Prefix",
    [agent+"modes/interactive/theme/theme.ts"]: "getLanguageFromPath highlightCode interactiveAgentTheme",
    [agent+"modes/interactive/tui-runtime.ts"]: "loadTuiRuntime",
    [agent+"package-metadata.ts"]: "getReadmePath",
    [agent+"shell-utils.ts"]: "sanitizeBinaryOutput",
    [agent+"utils/image-resize.ts"]: "processImage",
    [agent+"utils/mime.ts"]: "detectSupportedImageMimeType",
    [agent+"utils/paths.ts"]: "formatPathRelativeToCwdOrAbsolute",
    [agent+"embedded-agent-runner/tool-result-text-budget.ts"]: "estimateToolResultTextChars sliceToolResultTextToBudget",
    [tools+"private-temp-file.ts"]: "savedOutputExpiredMessage",
    [tools+"read-file.ts"]: "captureLocalReadFile readLocalFile",
  };
  for (const [name, names] of Object.entries(unused)) shim(name, disabled(...names.split(" ")));

  const builtins = new Set(["node:async_hooks", "node:crypto", "node:fs/promises", "node:os", "node:path"]);
  registerHooks({
    resolve(spec, context, next) {
      if (builtins.has(spec)) return next(spec, context);
      let name = spec;
      if (spec.startsWith(".")) {
        const parent = posix.dirname(context.parentURL.slice("pinned:".length));
        name = posix.join(parent, spec.replace(/\.js$/, ".ts"));
      } else if (spec.startsWith("@openclaw/normalization-core/") || spec === "@openclaw/llm-core/types") {
        name = spec.replace(/^@openclaw\/([^/]+)\//, "packages/$1/src/") + ".ts";
      }
      if (!Object.hasOwn(sources, name)) throw Error("unreviewed module " + name);
      return {url: "pinned:" + name, shortCircuit: true};
    },
    load(url, context, next) {
      if (builtins.has(url)) return next(url, context);
      const bytes = sources[url.slice("pinned:".length)];
      return {format: "module", source: stripTypeScriptTypes(bytes), shortCircuit: true};
    },
  });
}

function validateToolArguments(tool, call) {
  const args = call.arguments;
  const keys = Object.keys(args).sort().join(",");
  if (call.name === tool.name && args.path === "routes.json") {
    if (tool.name === "read" && keys === "path") return args;
    if (tool.name === "write" && keys === "content,path" &&
        /^\{"Jules":"(Maple|Willow)","Quinn":"(Birch|Cedar)"\}$/.test(args.content)) return args;
  }
  if (call.name === "write" && tool.name === "write" && keys === "content,path" &&
      /^(Birch|Cedar|Maple|Willow)\/(printer|cable|travel|freight)\.txt$/.test(args.path) &&
      args.path.split("/")[1] === args.content + ".txt") return args;
  throw Error("unexpected tool input");
}
