import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";

const sourceUrl = (path) => new URL(path.replace(/^\.\.\/src\/(?:surfaces|query)\//, (prefix) => prefix.replace("../src/", "../../workspace/src/")), import.meta.url);
const read = (path) => readFileSync(sourceUrl(path), "utf8");
test("product entrypoints do not import native conversations", () => {
  for (const path of ["../src/surfaces/agent/provider-observation-surface.tsx",
    "../src/surfaces/knowledge/knowledge-surface.tsx",
    "../src/mobile-next/MobileNextApplication.tsx",
    "../src/surfaces/operations/team-acquisition.tsx"]) {
    const source = read(path);
    assert.doesNotMatch(source, /ChatSurface|MobileResidentChatSurface|acquisitionApi\.assistant/);
  }
  for (const path of ["../src/surfaces/agent/provider-observation-surface.tsx",
    "../src/mobile-next/MobileNextApplication.tsx",
    "../src/surfaces/operations/team-acquisition.tsx"]) {
    const source = read(path);
    assert.match(source, /ProviderSurface/);
  }
  const notebook = read("../src/surfaces/knowledge/knowledge-surface.tsx");
  assert.match(notebook, /notebookProviderHref/);
  assert.doesNotMatch(notebook, /ProviderSurface|notebookAssistantHref/);
  assert.doesNotMatch(read("../src/query/index.ts"), /assistant\.api|assistant\.queries/);
  assert.equal(existsSync(sourceUrl("../src/surfaces/assistant")), false);
  assert.doesNotMatch(read("../src/query/index.ts"), /speech\.api|speechApi/);
});
test("Provider surface reads common observations, never controls native engines", () => {
  const source = read("../src/surfaces/agent/provider-surface.tsx");
  assert.match(source, /residentApi\.connections/);
  assert.match(source, /尚未连接外部 Agent/);
  assert.match(source, /Provider 上报暂不可达/);
  assert.doesNotMatch(source, /assistantApi|EventSource|streamAssistantEvents|automationAction/);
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
