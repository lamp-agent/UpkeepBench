// One process per user message. Only the synthetic business files and the
// chosen conversation survive. The harness owns the linear JSONL append.
import {registerHooks, stripTypeScriptTypes} from "node:module";
import {posix, resolve} from "node:path";
import {readFileSync, readSync, writeSync, appendFileSync, existsSync} from "node:fs";
import {access, readFile} from "node:fs/promises";
import assert from "node:assert/strict";

assert.equal(Number(process.versions.node.split(".")[0]), 26);
for (const capability of ["net", "child", "worker", "addons", "ffi"]) {
  assert.equal(process.permission.has(capability), false, capability);
}
assert(!process.permission.has("fs.read", resolve("..")));
assert(!process.permission.has("fs.write", resolve("..")));
// Requests are lockstep, ASCII JSON lines. The host never pipelines messages.
function receive() {
  const buffer = Buffer.alloc(16384);
  let text = "";
  do {
    const count = readSync(0, buffer, 0, buffer.length);
    assert(count > 0 && text.length < 2 * 1024 * 1024);
    text += buffer.toString("ascii", 0, count);
  } while (!text.endsWith("\n"));
  return JSON.parse(text);
}
function send(value) {
  writeSync(1, JSON.stringify(value) + "\n");
}
const {sources, user, chat, invoices} = receive();
assert(["orders", "next"].includes(chat));
linkSources(sources);
const {runAgentLoop} = await import("packages/agent-core/src/agent-loop.ts");
const {appendToolRepeatNote} = await import("packages/agent-core/src/tool-repeat-guard.ts");
const {buildSessionContext} = await import("packages/agent-core/src/harness/session/session.ts");
const {parseSessionEntries} = await import("src/agents/sessions/session-manager-jsonl.ts");
const {createReadTool} = await import("src/agents/sessions/tools/read.ts");
const {createWriteTool} = await import("src/agents/sessions/tools/write.ts");

const folder = resolve("files");
const tools = [
  createReadTool(folder, {modelHasVision: false, operations: {
    access: p => access(p),
    readFile: p => readFile(p),
    detectImageMimeType: () => undefined,
  }}),
  createWriteTool(folder),
];
const transcript = "sessions/" + chat + ".jsonl";
const restore = () => parseSessionEntries(existsSync(transcript) ? readFileSync(transcript, "utf8") : "");
const entries = restore();
const history = buildSessionContext(entries).messages;
const events = [], receipts = [];
const repeated = [], unchanged = [];
let calls = 0;
const model = {id: "filing", api: "fixture", provider: "fixture", input: ["text"]};

function recordResult(messages) {
  const result = messages.at(-1);
  const request = messages.at(-2).content[0];
  assert.equal(request.type, "toolCall");
  assert.equal(result.role, "toolResult");
  assert.equal(result.toolCallId, request.id);
  assert.equal(result.toolName, request.name);
  if (result.isError) throw Error(result.content[0].text);
  if (result.content.length > 1) {
    const note = appendToolRepeatNote({content: [result.content[0]]},
      {kind: "note", count: 3, toolCallId: request.id, toolName: request.name});
    assert.deepEqual(result.content, note.content);
    repeated.push(receipts.length + 1);
  }
  const {path, content} = request.arguments;
  const disk = readFileSync(resolve(folder, path), "utf8");
  if (request.name === "read") {
    assert.equal(result.content[0].text, disk);
    return {choice: {action: "read"}, result: {defaults: JSON.parse(disk)}};
  }
  assert.equal(disk, content);
  if (result.details?.changed === false) unchanged.push(receipts.length + 1);
  const choice = path === "routes.json" ? {action: "set", ...JSON.parse(disk)} :
    {action: "file", folder: path.split("/")[0], invoice: disk};
  return {choice, result: {written: path}};
}

function stream(_, context) {
  const index = calls++;
  assert(index <= 5);
  const {messages} = context;
  if (index) receipts.push(recordResult(messages));
  send({
    conversation: messages.filter(m => m.role === "user").map(m => m.content),
    invoices, steps: structuredClone(receipts), remaining: 5-index,
  });
  const item = receive();
  assert(!item || index < 5);
  if (item) validateToolArguments(item, item);
  const message = {
    role: "assistant", api: model.api, provider: model.provider, model: model.id,
    timestamp: Date.now(), stopReason: item ? "toolUse" : "stop",
    content: item ? [{type: "toolCall", id: "call-" + entries.length + "-" + index, ...item}] :
      [{type: "text", text: "done"}],
    usage: {input: 0, output: 0, cacheRead: 0, cacheWrite: 0, totalTokens: 0,
      cost: {input: 0, output: 0, cacheRead: 0, cacheWrite: 0, total: 0}},
  };
  return {
    async *[Symbol.asyncIterator]() { yield {type: "done", reason: message.stopReason, message}; },
    result: async () => message,
  };
}
function emit(event) {
  if (event.type === "tool_execution_end" && event.isError) throw Error(event.result.content[0].text);
  if (event.type === "message_end" && event.message.stopReason === "error") {
    throw Error(event.message.errorMessage || "assistant error");
  }
  if (["agent_start", "agent_end", "tool_execution_start", "tool_execution_end"].includes(event.type)) {
    events.push(event.type + (event.toolName ? "/" + event.toolName : ""));
  }
}
const created = await runAgentLoop(
  [{role: "user", content: user, timestamp: Date.now()}],
  {systemPrompt: "File invoices.", messages: history, tools},
  {model, convertToLlm: messages => messages, toolExecution: "sequential", thinkingLevel: "off"},
  emit, undefined, stream,
);
assert.equal(created.at(-1).stopReason, "stop");
let parentId = entries.at(-1)?.id ?? null;
for (const [i, message] of created.entries()) {
  const id = "entry-" + (entries.length+i);
  const row = {type: "message", id, parentId, timestamp: new Date().toISOString(), message};
  appendFileSync(transcript, JSON.stringify(row) + "\n");
  parentId = id;
}
const reloaded = buildSessionContext(restore()).messages;
assert.deepEqual(reloaded, JSON.parse(JSON.stringify([...history, ...created])));
send({
  runtime: {node: process.version, platform: process.platform}, events, repeated, unchanged,
  restored: history.map(row => row.role), appended: created.map(row => row.role),
});
