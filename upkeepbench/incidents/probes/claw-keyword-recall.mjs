import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { DatabaseSync } from "node:sqlite";
import { isDeepStrictEqual } from "node:util";

// Keep the complete SDK entry point and its original workspace dependencies.
const aliases = new Map([
  ["openclaw/plugin-sdk/string-coerce-runtime", "/tmp/src/src/plugin-sdk/string-coerce-runtime.ts"],
  ["@openclaw/normalization-core/string-coerce", "/tmp/src/packages/normalization-core/src/string-coerce.ts"],
]);
registerHooks({
  resolve(specifier, context, next) {
    return next(aliases.get(specifier) ?? specifier, context);
  },
});
const { buildFtsQuery } = await import("/tmp/src/extensions/memory-core/src/memory/keyword-query.ts");
const { notes, query } = JSON.parse(readFileSync(0, "utf8"));
const db = new DatabaseSync(":memory:");
try {
  db.exec("CREATE VIRTUAL TABLE notes USING fts5(body, tokenize='trigram')");
  const insert = db.prepare("INSERT INTO notes(body) VALUES (?)");
  for (const note of notes) insert.run(note);
  const match = buildFtsQuery(query, "trigram");
  const results = db.prepare("SELECT rowid FROM notes WHERE notes MATCH ? ORDER BY rowid").all(match);
  const stored = db.prepare("SELECT body FROM notes ORDER BY rowid").all();
  console.log(JSON.stringify({
    matched_rows: results.map((row) => row.rowid),
    notes_intact: isDeepStrictEqual(stored.map((row) => row.body), notes),
  }));
} finally {
  db.close();
}
