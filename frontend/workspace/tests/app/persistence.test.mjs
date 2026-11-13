import assert from "node:assert/strict";
import test from "node:test";
import { MutationObserver, QueryClient, dehydrate } from "@tanstack/react-query";
import { ApiClient } from "../../src/query/api-client.ts";
import { createOperationQueryCache } from "../../src/query/operation-context.ts";
import { operationMutationOptions, operationVariables } from "../../src/query/operation-mutation.ts";
import { initializeQueryPersistence, QUERY_CACHE_VERSION } from "../../src/query/persistence.ts";
import { mergePersistedQueries } from "../../src/platform/query-persistence.ts";
import { beginOperation } from "../../src/platform/diagnostics.ts";
import { updateConnectionState } from "../../src/query/connection-state.ts";

const server = "https://oc.example";
const probe = (account) => ({
  login_required: true, authed: true, user: account,
  principal: { id: account, kind: "account", permission_revision: 1, access_revision: 0 },
});
const identity = (account) => ({ server, account, revision: "account:1:0" });
const nextTick = () => new Promise((resolve) => setTimeout(resolve, 10));
function ready() {
  updateConnectionState({ network: "online", compatible: true, identityVerified: true, transitioning: false, cacheError: null, actionError: null });
}
function driver(account, initial = null) {
  let state = { epoch: 1, identity: identity(account), client: initial, error: null };
  const listeners = new Set();
  const writes = [];
  return {
    writes,
    get current() { return state; },
    async restore() { return state; },
    async persist(client, epoch) {
      if (epoch !== state.epoch) return false;
      writes.push(structuredClone(client));
      state = { ...state, client: mergePersistedQueries(state.client, client) };
      return true;
    },
    async clear() {
      state = { epoch: state.epoch + 1, identity: null, client: null, error: null };
      for (const listener of listeners) listener({ ...state, kind: "clear" });
    },
    observe(listener) { listeners.add(listener); return () => listeners.delete(listener); },
    switchAccount(account) {
      state = { epoch: state.epoch + 1, identity: identity(account), client: null, error: null };
      for (const listener of listeners) listener({ ...state, kind: "scope" });
    },
  };
}
function cached(account, buster = QUERY_CACHE_VERSION) {
  const client = new QueryClient();
  client.setQueryData(["deployment-probe", "principal"], probe(account));
  client.setQueryData(["message", "list"], { value: "seen before" });
  const value = { buster, timestamp: Date.now(), clientState: dehydrate(client) };
  client.clear();
  return value;
}

test("official hydration restores content synchronously before fetching and busts incompatible contracts", async () => {
  ready();
  const client = new QueryClient({ queryCache: createOperationQueryCache() });
  const storage = driver("alice", cached("alice"));
  const stop = await initializeQueryPersistence(client, storage);
  assert.deepEqual(client.getQueryData(["message", "list"]), { value: "seen before" });
  assert.equal(client.getQueryState(["message", "list"]).dataUpdatedAt, 0);
  stop(); client.clear();
  const changed = new QueryClient({ queryCache: createOperationQueryCache() });
  const old = driver("alice", cached("alice", "retired-contract"));
  const close = await initializeQueryPersistence(changed, old);
  assert.equal(changed.getQueryData(["message", "list"]), undefined);
  assert.equal(old.current.client, null);
  close(); changed.clear(); ready();
});

test("optimistic state is never durable before its server receipt", async () => {
  ready();
  const client = new QueryClient({ queryCache: createOperationQueryCache() });
  client.setQueryData(["deployment-probe", "principal"], probe("alice"));
  const storage = driver("alice");
  const stop = await initializeQueryPersistence(client, storage);
  client.setQueryData(["work", "task", "1"], { revision: 1 });
  await nextTick();
  let confirm;
  const mutation = new MutationObserver(client, operationMutationOptions({
    onMutate: () => { client.setQueryData(["work", "task", "1"], { revision: "optimistic" }); },
    mutationFn: () => new Promise((resolve) => { confirm = resolve; }),
    onSuccess: (value) => { client.setQueryData(["work", "task", "1"], value); },
  }));
  beginOperation({ event: "click", control: "button", name: "保存" });
  const pending = mutation.mutate(operationVariables(undefined));
  await nextTick();
  assert.ok(storage.writes.every((write) => !JSON.stringify(write).includes("optimistic")));
  confirm({ revision: 2 });
  await pending;
  await nextTick();
  assert.ok(storage.writes.some((write) => write.clientState.queries.some((query) => query.queryKey[0] === "work" && query.state.data.revision === 2)));
  stop(); client.clear(); ready();
});

test("a profile switch fences old readers and never rolls old optimistic facts into the new account", async () => {
  ready();
  const client = new QueryClient({ queryCache: createOperationQueryCache() });
  const storage = driver("alice", cached("alice"));
  const stop = await initializeQueryPersistence(client, storage);
  ready();
  let fetches = 0;
  const api = new ApiClient({ fetch: async () => { fetches += 1; return new Response("{}"); } });
  const old = api.forOperation();
  let reject;
  let rolledBack = false;
  const mutation = new MutationObserver(client, operationMutationOptions({
    mutationFn: () => new Promise((_resolve, fail) => { reject = fail; }),
    onError: () => { rolledBack = true; client.setQueryData(["private", "alice"], "must not return"); },
  }));
  const pending = mutation.mutate(operationVariables(undefined));
  const failed = assert.rejects(pending);
  await nextTick();
  storage.switchAccount("bob");
  reject(new Error("cancelled"));
  await failed;
  await assert.rejects(old.get("/v1/work/tasks"), /账号已改变/);
  assert.equal(fetches, 0);
  assert.equal(rolledBack, false);
  assert.equal(client.getQueryData(["private", "alice"]), undefined);
  assert.equal(storage.current.identity.account, "bob");
  assert.equal(storage.current.client, null);
  stop(); client.clear(); ready();
});

test("an authorization-denied cached read is purged from durable merge storage without an error loop", async () => {
  ready();
  const client = new QueryClient({ queryCache: createOperationQueryCache() });
  const storage = driver("alice", cached("alice"));
  const stop = await initializeQueryPersistence(client, storage);
  ready();
  const forbidden = async () => { throw Object.assign(new Error("not exposed"), { status: 403 }); };
  await assert.rejects(client.fetchQuery({ queryKey: ["message", "list"], queryFn: forbidden, retry: false }));
  await nextTick();
  assert.equal(storage.current.epoch, 2);
  assert.equal(storage.current.client, null);
  assert.equal(client.getQueryData(["message", "list"]), undefined);
  client.setQueryData(["deployment-probe", "principal"], probe("alice"));
  await nextTick();
  await assert.rejects(client.fetchQuery({ queryKey: ["message", "list"], queryFn: forbidden, retry: false }));
  await nextTick();
  assert.equal(storage.current.epoch, 2);
  assert.ok(!storage.current.client || storage.current.client.clientState.queries.every((query) => query.queryKey[0] !== "message"));
  stop(); client.clear(); ready();
});
