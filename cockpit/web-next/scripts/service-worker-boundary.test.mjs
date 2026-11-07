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

test("Web service worker cannot handle standalone Desktop HTML or assets", () => {
  for (const path of ["/cockpit?surface=desktop", "/cockpit?surface=desktop&v=agent", "/?surface=desktop", "/_oc_desktop", "/_oc_desktop/index.html"]) {
    assert.equal(handled(path), false, path);
  }
  assert.equal(handled("/_oc_desktop/assets/main.js", "cors", "script"), false);
  assert.equal(handled("/_oc_desktop/assets/main.css", "cors", "style"), false);
});

test("Web service worker retains browser/mobile offline handling and API exclusions", () => {
  for (const path of ["/cockpit", "/cockpit?v=agent", "/m", "/m/chat", "/m/work"]) {
    assert.equal(handled(path), true, path);
  }
  assert.equal(handled("/assets/main.js", "cors", "script"), true);
  assert.equal(handled("/api/me"), false);
  assert.equal(handled("/"), false);
});
