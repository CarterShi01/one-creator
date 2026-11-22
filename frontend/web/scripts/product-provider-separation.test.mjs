import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";

const sourceUrl = (path) => new URL(path.replace(/^\.\.\/src\/(?:surfaces|query)\//, (prefix) => prefix.replace("../src/", "../../workspace/src/")), import.meta.url);
const read = (path) => readFileSync(sourceUrl(path), "utf8");
test("product entrypoints do not import native conversations", () => {
  for (const path of ["../src/surfaces/agent/agent-page.tsx",
    "../src/mobile-next/MobileNextApplication.tsx"]) {
    const source = read(path);
    assert.doesNotMatch(source, /ChatSurface|MobileResidentChatSurface/);
  }
  // Team capability construction (能力建设) was removed with its page.
  assert.equal(existsSync(sourceUrl("../src/surfaces/operations/team-acquisition.tsx")), false);
  // The 外部 Agent page was removed; Provider reports stay readable on 系统 › 信息集成 and the phone.
  assert.equal(existsSync(sourceUrl("../src/surfaces/agent/provider-surface.tsx")), false);
  assert.equal(existsSync(sourceUrl("../src/surfaces/agent/provider-observation-surface.tsx")), false);
  // 知识同步 was removed in round one: sessions and their 归档方案 live on each Agent.
  assert.equal(existsSync(sourceUrl("../src/surfaces/agent/agent-knowledge.tsx")), false);
  assert.match(read("../src/mobile-next/MobileNextApplication.tsx"), /MobileAgentSurface/);
  assert.match(read("../src/mobile-next/MobileAgentSurface.tsx"), /residentApi\.connections/);
  assert.equal(existsSync(sourceUrl("../src/surfaces/knowledge")), false);
  assert.doesNotMatch(read("../src/query/index.ts"), /assistant\.api|assistant\.queries/);
  assert.equal(existsSync(sourceUrl("../src/surfaces/assistant")), false);
  assert.doesNotMatch(read("../src/query/index.ts"), /speech\.api|speechApi/);
});
test("Provider reports are read as common observations, never control native engines", () => {
  for (const path of ["../src/mobile-next/MobileAgentSurface.tsx", "../src/query/information.queries.ts"]) {
    const source = read(path);
    assert.match(source, /residentApi\.connections/);
    assert.doesNotMatch(source, /assistantApi|EventSource|streamAssistantEvents|automationAction/);
  }
});
test("product views layer does not relay private assistant HTTP or SSE", () => {
  const source = read("../../workspace/src/query/views/routes.ts");
  assert.doesNotMatch(source, /relayAssistant|\/v1\/team\/ops\/assistant\//);
  assert.match(source, /\/v1\/resident\/providers/);
  assert.match(source, /\/v1\/resident\/connections/);
});
test("mock has an explicit separate artifact", () => {
  for (const path of ["../mock-hermes", "../vite.mock-hermes.config.ts",
    "../src/query/assistant.api.ts", "../src/mobile-next/MobileResidentChatSurface.tsx",
    "../../workspace/src/query/views/assistant.ts", "../../workspace/src/query/views/speech.ts", "../../../oc_app/http_api/speech.py",
    "../../../oc_app/modules/speech"]) {
    assert.equal(existsSync(sourceUrl(path)), false, path);
  }
  assert.doesNotMatch(read("../package.json"), /build:mock|hermes/);
  assert.doesNotMatch(read("../vite.config.ts"), /mock-hermes|ChatSurface/);
});
