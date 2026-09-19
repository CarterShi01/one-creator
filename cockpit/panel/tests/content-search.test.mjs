import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { contentSearchRequest } from "../dist/panel/src/content-search.js";
import { memoryReadRequest } from "../dist/panel/src/authority.js";

test("search params are bounded and owner-scoped without caller identity", () => {
  const url = new URL("https://oc.test/api/desk/search?query=topic&path=folder&limit=20");
  assert.equal(contentSearchRequest(url, "desk").toString(), "query=topic&limit=20&path=folder");
  for (const params of ["", "query=", "query=%20", "query=x&limit=0", "query=x&limit=101",
    "query=x&limit=NaN", "query=x&path=../secret", "query=x&path=.oc-meta/trash",
    "query=x&path=a/%252f", "query=x&path=a/.secret", "query=x&path=/etc",
    "query=x&target_uri=viking://", "query=x&principal=owner", "query=x&query=y", "query=x%00"]) {
    assert.throws(() => contentSearchRequest(new URL(`https://oc.test/api/desk/search?${params}`), "desk"));
  }
  assert.throws(() => contentSearchRequest(url, "memory"));
  assert.throws(() => contentSearchRequest(new URL("https://oc.test/?query=x&projects=private"), "memory"));
});

test("Panel search remains behind authentication and delegates to owner with principal bearer", () => {
  const source = readFileSync(new URL("../src/server.ts", import.meta.url), "utf8");
  const start = source.indexOf('if (path === "/api/desk/search"');
  const end = source.indexOf('if (path === "/api/memory/read")', start);
  const section = source.slice(start, end);
  assert.match(section, /fetchOcApp\(`\/v1\/\$\{owner\}\/search\?/);
  assert.match(section, /tunnelAs\(principal\)/);
  assert.match(section, /error instanceof TunnelRejected/);
  assert.match(section, /send\(res, error.status/);
  assert.match(section, /error.status === 503 \? "source_unavailable"/);
  assert.doesNotMatch(section, /不支持语义搜索|error.status === 501/);
  assert.doesNotMatch(section, /api\/v1\/search\/find|OpenViking|process\.env/);
});

test("Task search results preserve nested and encoded original refs without accepting hidden or traversal", () => {
  const principal = { id: "alice", kind: "account" };
  for (const tail of ["promotions/candidate.md", "notes/%E4%B8%AD%E6%96%87.md", "nested/result.json"]) {
    const ref = `memory://project/demo/tasks/7/context/${tail}`;
    const checked = memoryReadRequest(new URL(`https://oc.test/?ref=${encodeURIComponent(ref)}`), principal);
    assert.equal(checked.ref, ref);
  }
  for (const tail of ["../secret.md", "%2e%2e/secret.md", "a%2fb.md", ".oc-meta/receipt.md",
    "a/.hidden.md", "a/%252e.md", "a//b.md", "a.bin", "a.md?secret=1"]) {
    const ref = `memory://project/demo/tasks/7/context/${tail}`;
    assert.deepEqual(memoryReadRequest(new URL(`https://oc.test/?ref=${encodeURIComponent(ref)}`), principal), { error: "not_found" });
  }
});