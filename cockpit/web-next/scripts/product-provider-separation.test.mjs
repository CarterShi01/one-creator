import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
test("product entrypoints do not import native conversations", () => {
  for (const path of ["../src/surfaces/assistant/assistant-surface.tsx",
    "../src/surfaces/knowledge/knowledge-surface.tsx",
    "../src/mobile-next/MobileNextApplication.tsx",
    "../src/surfaces/operations/team-acquisition.tsx"]) {
    const source = read(path);
    assert.doesNotMatch(source, /ChatSurface|MobileResidentChatSurface|acquisitionApi\.assistant/);
    assert.match(source, /ProviderSurface/);
  }
  assert.doesNotMatch(read("../src/query/index.ts"), /assistant\.api|assistant\.queries/);
});
test("Provider surface reads common observations, never controls native engines", () => {
  const source = read("../src/surfaces/agent/provider-surface.tsx");
  assert.match(source, /residentApi\.connections/);
  assert.match(source, /尚未连接外部 Agent/);
  assert.match(source, /Provider 上报暂不可达/);
  assert.doesNotMatch(source, /assistantApi|EventSource|streamAssistantEvents|automationAction/);
});
test("product Panel does not relay private assistant HTTP or SSE", () => {
  const source = read("../../panel/src/server.ts");
  assert.doesNotMatch(source, /relayAssistant|\/v1\/team\/ops\/assistant\//);
  assert.match(source, /\/v1\/resident\/providers/);
  assert.match(source, /\/v1\/resident\/connections/);
});
test("mock has an explicit separate artifact", () => {
  for (const path of ["../mock-hermes", "../vite.mock-hermes.config.ts",
    "../src/query/assistant.api.ts", "../src/mobile-next/MobileResidentChatSurface.tsx",
    "../../panel/src/assistant.ts"]) {
    assert.equal(existsSync(new URL(path, import.meta.url)), false, path);
  }
  assert.doesNotMatch(read("../package.json"), /build:mock|hermes/);
  assert.doesNotMatch(read("../vite.config.ts"), /mock-hermes|ChatSurface/);
});