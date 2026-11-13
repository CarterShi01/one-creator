import assert from "node:assert/strict";
import test from "node:test";
import { MutationObserver, QueryClient } from "@tanstack/react-query";
import { ApiClient } from "../../src/query/api-client.ts";
import { createOcReader } from "../../src/query/views/client.ts";
import { createOperationQueryCache } from "../../src/query/operation-context.ts";
import { operationMutationOptions, operationVariables } from "../../src/query/operation-mutation.ts";
import { beginOperation, configureDiagnostics, currentOperationId } from "../../src/platform/diagnostics.ts";
import { changeRequestContext } from "../../src/platform/request-context.ts";

test("mutation, multi-await reader and success refetch keep each originating action", async () => {
  const records = [];
  configureDiagnostics({ append: async (record) => { records.push(record); } });
  const client = new QueryClient({ queryCache: createOperationQueryCache(), defaultOptions: { queries: { retry: false } } });
  const api = new ApiClient({ fetch: async () => new Response('{"ok":true}') });
  const gates = new Map();
  const options = operationMutationOptions({
    mutationFn: async (value, operation) => {
      const reader = createOcReader(api.forOperation());
      await reader.post("/v1/messages/read", {});
      await new Promise((resolve) => gates.set(value, resolve));
      await reader.get("/v1/messages");
      await operation.run(() => api.get("/v1/work/tasks"));
      return value;
    },
    onSuccess: async (value, _variables, _result, operation) => {
      await Promise.resolve();
      await operation.run(() => client.fetchQuery({
        queryKey: ["confirmation", value],
        queryFn: async () => {
          const reader = createOcReader(api.forOperation());
          await Promise.resolve();
          return reader.get("/v1/messages/confirmation");
        },
      }));
    },
  });
  try {
    const first = beginOperation({ event: "click", control: "button", name: "标记已读" });
    const a = new MutationObserver(client, options).mutate(operationVariables("a"));
    const second = beginOperation({ event: "click", control: "button", name: "暂停" });
    const b = new MutationObserver(client, options).mutate(operationVariables("b"));
    await new Promise((resolve) => setTimeout(resolve, 10));
    gates.get("b")();
    await b;
    gates.get("a")();
    await a;
    const requests = records.filter((record) => record.type === "request");
    assert.equal(requests.filter((record) => record.operationId === first).length, 4);
    assert.equal(requests.filter((record) => record.operationId === second).length, 4);
    assert.equal(currentOperationId(), null);
    await client.fetchQuery({ queryKey: ["background"], queryFn: () => api.get("/v1/me") });
    assert.equal(records.at(-1).operationId, null);
  } finally { client.clear(); configureDiagnostics(null); }
});

test("failure callbacks preserve the operation without logging input or exception text", async () => {
  const records = [];
  configureDiagnostics({ append: async (record) => { records.push(record); } });
  const client = new QueryClient();
  const operationId = beginOperation({ event: "click", control: "button", name: "保存" });
  let observed;
  const observer = new MutationObserver(client, operationMutationOptions({
    mutationFn: async () => { await Promise.resolve(); throw new Error("private input"); },
    onError: (_error, _variables, _context, operation) => { observed = operation.operationId; },
  }));
  try {
    await assert.rejects(observer.mutate(operationVariables("private input")));
    assert.equal(observed, operationId);
    assert.equal(records.find((record) => record.content.event === "mutation-failed").operationId, operationId);
    assert.doesNotMatch(JSON.stringify(records), /private input/);
  } finally { client.clear(); configureDiagnostics(null); }
});

test("a deferred operation continuation cannot submit its old intent under a replacement account", async () => {
  const client = new QueryClient();
  let release, calls = 0;
  const api = new ApiClient({ fetch: async () => { calls++; return new Response("{}"); } });
  const observer = new MutationObserver(client, operationMutationOptions({
    mutationFn: async (_value, operation) => {
      await new Promise((resolve) => { release = resolve; });
      return operation.run(() => api.request("/v1/work/tasks", { method: "POST", body: "{}" }));
    },
  }));
  const pending = observer.mutate(operationVariables(undefined));
  const rejected = assert.rejects(pending);
  await new Promise((resolve) => setTimeout(resolve, 10));
  changeRequestContext("replacement");
  release();
  await rejected;
  assert.equal(calls, 0);
  client.clear();
});
