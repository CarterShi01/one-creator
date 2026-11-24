"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createRuntimeOperationGate } = require("../lib/runtime-operation.cjs");

function deferred() {
  let resolve, reject;
  const promise = new Promise((ok, fail) => { resolve = ok; reject = fail; });
  return { promise, resolve, reject };
}

test("overlapping status reads share one native runtime result", async () => {
  const gate = createRuntimeOperationGate();
  const pending = deferred();
  let calls = 0;
  const first = gate.run("status", async () => { calls += 1; return pending.promise; });
  const second = gate.run("status", async () => { calls += 1; return { phase: "wrong" }; });
  assert.equal(gate.busy, true);
  pending.resolve({ phase: "ready" });
  assert.deepEqual(await Promise.all([first, second]), [{ phase: "ready" }, { phase: "ready" }]);
  assert.equal(calls, 1);
  assert.equal(gate.busy, false);
});

test("a startup status waits for an active mutation instead of showing a busy error", async () => {
  const gate = createRuntimeOperationGate();
  const pending = deferred();
  const mutation = gate.run("connect-view", () => pending.promise);
  let statusCalls = 0;
  const status = gate.run("status", async () => { statusCalls += 1; return { phase: "ready" }; });
  await Promise.resolve();
  assert.equal(statusCalls, 0);
  pending.resolve({ phase: "ready" });
  await mutation;
  assert.deepEqual(await status, { phase: "ready" });
  assert.equal(statusCalls, 1);
});

test("a second mutation remains an explicit closed busy result", async () => {
  const gate = createRuntimeOperationGate();
  const pending = deferred();
  const first = gate.run("create", () => pending.promise);
  await assert.rejects(gate.run("disconnect", async () => ({})), (error) => error.code === "busy" && !error.message.includes("oc:invoke"));
  pending.resolve({ phase: "ready" });
  await first;
});
