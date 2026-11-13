import assert from "node:assert/strict";
import test from "node:test";
import { MutationObserver, QueryClient } from "@tanstack/react-query";
import { optimisticQueries } from "../../src/query/optimistic.ts";
import { operationMutationOptions, operationVariables } from "../../src/query/operation-mutation.ts";
import { connectionState, updateConnectionState } from "../../src/query/connection-state.ts";
import { changeRequestContext } from "../../src/platform/request-context.ts";

const key = ["test-object", "1"];
const tick = () => new Promise((resolve) => setTimeout(resolve, 10));
function deferred() {
  let resolve, reject;
  const promise = new Promise((ok, fail) => { resolve = ok; reject = fail; });
  return { promise, resolve, reject };
}
function ready() {
  updateConnectionState({ network: "online", compatible: true, identityVerified: true, transitioning: false, actionError: null });
}
function setup(request) {
  ready();
  const client = new QueryClient();
  client.setQueryData(key, { title: "before", revision: 1 });
  const options = operationMutationOptions({
    mutationFn: request,
    optimistic: {
      scope: "test-object/1",
      updates: [optimisticQueries({ queryKey: key, exact: true }, (data, title) => ({ ...data, title }))],
      confirm: (data, _variables, cache, keys) => { for (const key of keys) cache.setQueryData(key, data); },
    },
  });
  const observer = new MutationObserver(client, options);
  return { client, observer, options };
}

test("the intended view changes before a receipt, then only server fields survive", async () => {
  const request = deferred();
  const f = setup(() => request.promise);
  const pending = f.observer.mutate(operationVariables("intended"));
  await tick();
  assert.deepEqual(f.client.getQueryData(key), { title: "intended", revision: 1 });
  request.resolve({ title: "server-confirmed", revision: 2 });
  await pending;
  assert.deepEqual(f.client.getQueryData(key), { title: "server-confirmed", revision: 2 });
  f.client.clear();
});

test("a failed write restores its snapshot and produces the shared failure notice", async () => {
  const request = deferred();
  const f = setup(() => request.promise);
  const pending = f.observer.mutate(operationVariables("intended"));
  const rejected = assert.rejects(pending);
  await tick();
  request.reject(new Error("not logged"));
  await rejected;
  assert.deepEqual(f.client.getQueryData(key), { title: "before", revision: 1 });
  assert.ok(connectionState().actionError);
  assert.doesNotMatch(connectionState().actionError, /not logged/);
  f.client.clear();
});

test("a newer live fact is never overwritten by an old rollback or receipt", async () => {
  for (const success of [false, true]) {
    const request = deferred();
    const f = setup(() => request.promise);
    const pending = f.observer.mutate(operationVariables("intended"));
    const rejected = success ? null : assert.rejects(pending);
    await tick();
    f.client.setQueryData(key, { title: "newer live fact", revision: 3 });
    if (success) { request.resolve({ title: "older receipt", revision: 2 }); await pending; }
    else { request.reject(new Error("conflict")); await rejected; }
    assert.deepEqual(f.client.getQueryData(key), { title: "newer live fact", revision: 3 });
    f.client.clear();
  }
});

test("same-resource writes serialize the patch with the request, not ahead of it", async () => {
  const first = deferred(), second = deferred();
  let calls = 0;
  const f = setup(() => ++calls === 1 ? first.promise : second.promise);
  const other = new MutationObserver(f.client, f.options);
  const one = f.observer.mutate(operationVariables("first"));
  const two = other.mutate(operationVariables("second"));
  const rejected = assert.rejects(two);
  await tick();
  assert.equal(calls, 1);
  assert.equal(f.client.getQueryData(key).title, "first");
  first.resolve({ title: "first confirmed", revision: 2 });
  await one;
  await tick();
  assert.equal(calls, 2);
  assert.equal(f.client.getQueryData(key).title, "second");
  second.reject(new Error("second failed"));
  await rejected;
  assert.deepEqual(f.client.getQueryData(key), { title: "first confirmed", revision: 2 });
  f.client.clear();
});

test("offline actions fail before patching or entering the scoped request queue", async () => {
  let calls = 0;
  const f = setup(async () => { calls++; return {}; });
  updateConnectionState({ network: "offline" });
  await assert.rejects(f.observer.mutate(operationVariables("must not appear")), /离线/);
  assert.equal(calls, 0);
  assert.deepEqual(f.client.getQueryData(key), { title: "before", revision: 1 });
  f.client.clear(); ready();
});

test("a scope transition cannot roll old facts or an old error into the new account", async () => {
  const request = deferred();
  const f = setup(() => request.promise);
  const pending = f.observer.mutate(operationVariables("alice"));
  const rejected = assert.rejects(pending);
  await tick();
  changeRequestContext("bob");
  f.client.setQueryData(key, { title: "bob", revision: 8 });
  updateConnectionState({ actionError: null });
  request.reject(new Error("old error"));
  await rejected;
  assert.deepEqual(f.client.getQueryData(key), { title: "bob", revision: 8 });
  assert.equal(connectionState().actionError, null);
  f.client.clear();
});
