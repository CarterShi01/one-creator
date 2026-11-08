import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { runInNewContext } from "node:vm";
import test from "node:test";

const worker = await readFile(new URL("../public/sw.js", import.meta.url), "utf8");
const handlers = new Map();
runInNewContext(worker, {
  URL,
  Set,
  self: {
    location: { origin: "https://oc.example" },
    addEventListener: (name, handler) => handlers.set(name, handler),
  },
  fetch: async () => ({ ok: true, clone: () => ({}) }),
  caches: { match: async () => null, open: async () => ({ put: async () => undefined }) },
});

function handled(path, mode = "navigate", destination = "document") {
  let intercepted = false;
  handlers.get("fetch")({
    request: { method: "GET", url: new URL(path, "https://oc.example").href, mode, destination },
    respondWith: () => { intercepted = true; },
  });
  return intercepted;
}

test("Web service worker never handles OC App API, MCP or setup contract requests", () => {
  for (const path of ["/v1/me", "/v1/projects", "/v1/auth/start?return_to=%2Fcockpit", "/mcp", "/health/live", "/api/setup"]) {
    assert.equal(handled(path), false, path);
    assert.equal(handled(path, "cors", ""), false, path);
  }
});

test("Web service worker retains browser/mobile offline handling and API exclusions", () => {
  for (const path of ["/cockpit", "/cockpit?v=agent", "/m", "/m/chat", "/m/work"]) {
    assert.equal(handled(path), true, path);
  }
  assert.equal(handled("/assets/main.js", "cors", "script"), true);
  assert.equal(handled("/v1/me"), false);
  assert.equal(handled("/"), false);
});
