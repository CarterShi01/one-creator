import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { createAsyncTtlCache } from "../dist/panel/src/session.js";

test("members relay preserves the server-selected tenant identity", () => {
  const source = readFileSync(new URL("../src/server.ts", import.meta.url), "utf8");
  const start = source.indexOf('if (path.startsWith("/api/members"))');
  const end = source.indexOf('if (path === "/api/runtime/onboarding")', start);
  const section = source.slice(start, end);
  assert.match(section, /tenant_id: typeof accounts\.tenant_id === "string" \? accounts\.tenant_id : null/);
});

test("WorkOS admission and Omnigent handoff share the admitted Account principal", () => {
  const source = readFileSync(new URL("../src/server.ts", import.meta.url), "utf8");
  assert.match(source, /"\/v1\/account\/identity-session", "POST"/);
  assert.match(source, /path === "\/api\/workbench\/auth\/start"/);
  assert.match(source, /OIDC\.authorize\(url\.searchParams, principal\)/);
  assert.match(source, /target\.searchParams\.set\("return_to", config\.workbenchAuth\.completionPath\)/);
});

test("an unavailable Account authority is never reported as an expired session", () => {
  const source = readFileSync(new URL("../src/server.ts", import.meta.url), "utf8");
  const principalStart = source.indexOf("async function accountPrincipal");
  const principalEnd = source.indexOf("function tunnelAs", principalStart);
  const principalSection = source.slice(principalStart, principalEnd);
  assert.match(principalSection, /error instanceof AccountApiUnreachable\) throw error/);

  const admissionStart = source.indexOf("let principal: Principal | null");
  const admissionEnd = source.indexOf("if \(OIDC && req\.method", admissionStart);
  const admissionSection = source.slice(admissionStart, admissionEnd);
  assert.match(admissionSection, /send\(res, 503, \{ error: "account_api_unreachable"/);
});

test("session cache coalesces concurrent live lookups", async () => {
  const cache = createAsyncTtlCache({ ttlMs: 60_000, maxEntries: 4 });
  let calls = 0;
  let release;
  const gate = new Promise((resolve) => { release = resolve; });
  const load = async () => {
    calls += 1;
    await gate;
    return { id: "carter" };
  };

  const first = cache.get("digest", load);
  const second = cache.get("digest", load);
  release();

  assert.deepEqual(await first, { id: "carter" });
  assert.deepEqual(await second, { id: "carter" });
  assert.equal(calls, 1);
});

test("session cache expires successes and never caches unavailable authority", async () => {
  let now = 1_000;
  const cache = createAsyncTtlCache({
    ttlMs: 60,
    maxEntries: 4,
    clock: () => now,
  });
  let calls = 0;
  const load = async () => ({ revision: ++calls });

  assert.equal((await cache.get("live", load)).revision, 1);
  now += 59;
  assert.equal((await cache.get("live", load)).revision, 1);
  now += 1;
  assert.equal((await cache.get("live", load)).revision, 2);

  let unavailableCalls = 0;
  assert.equal(await cache.get("unavailable", async () => {
    unavailableCalls += 1;
    return null;
  }), null);
  assert.equal(await cache.get("unavailable", async () => {
    unavailableCalls += 1;
    return null;
  }), null);
  assert.equal(unavailableCalls, 2);
});

test("session cache is bounded and supports explicit logout eviction", async () => {
  const cache = createAsyncTtlCache({ ttlMs: 60_000, maxEntries: 1 });
  let calls = 0;
  const load = async () => ++calls;

  assert.equal(await cache.get("first", load), 1);
  assert.equal(await cache.get("second", load), 2);
  assert.equal(await cache.get("first", load), 3);
  cache.delete("first");
  assert.equal(await cache.get("first", load), 4);
});

test("session cache evicts every projection for a revoked account", async () => {
  const cache = createAsyncTtlCache({ ttlMs: 60_000, maxEntries: 4 });
  let calls = 0;
  const load = async (id) => ({ id, revision: ++calls });

  await cache.get("carter-old", () => load("carter"));
  await cache.get("carter-new", () => load("carter"));
  await cache.get("river", () => load("river"));
  cache.deleteWhere((principal) => principal.id === "carter");

  assert.equal((await cache.get("carter-old", () => load("carter"))).revision, 4);
  assert.equal((await cache.get("carter-new", () => load("carter"))).revision, 5);
  assert.equal((await cache.get("river", () => load("river"))).revision, 3);
});
