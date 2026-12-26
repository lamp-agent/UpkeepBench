import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { isDeepStrictEqual } from "node:util";

const aliases = new Map([
  ["openclaw/plugin-sdk/string-coerce-runtime", "/tmp/src/src/plugin-sdk/string-coerce-runtime.ts"],
  ["@openclaw/normalization-core/string-coerce", "/tmp/src/packages/normalization-core/src/string-coerce.ts"],
]);
registerHooks({
  resolve(specifier, context, next) {
    return next(aliases.get(specifier) ?? specifier, context);
  },
});
const { migrateVoiceCallLegacyConfigInput } = await import("/tmp/src/extensions/voice-call/src/config-migration.ts");
const input = JSON.parse(readFileSync(0, "utf8"));
const original = structuredClone(input);
const { config } = migrateVoiceCallLegacyConfigInput({ value: input });
const saved = structuredClone(config);
const replay = migrateVoiceCallLegacyConfigInput({ value: config });
const settings = saved.streaming.providers.openai;

console.log(JSON.stringify({
  model: settings.model,
  silence_ms: settings.silenceDurationMs,
  threshold: settings.vadThreshold,
  streaming_enabled: saved.streaming.enabled,
  legacy_fields: ["sttModel", "silenceDurationMs", "vadThreshold"].filter(
    (key) => Object.hasOwn(saved.streaming, key),
  ),
  input_intact: isDeepStrictEqual(original, input),
  repeat_stable: isDeepStrictEqual(saved, replay.config) && replay.changes.length === 0,
}));
