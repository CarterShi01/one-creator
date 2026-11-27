import assert from "node:assert/strict";
import test from "node:test";
import { QueryClient, QueryObserver } from "@tanstack/react-query";
import { initializeResourceChanges, fallbackPoll, resourceAffectsQuery } from "../../src/query/resource-changes.ts";
import { connectionState, updateConnectionState } from "../../src/query/connection-state.ts";
import { setRequestConnectionEpoch } from "../../src/platform/request-context.ts";
import { isResourceChange } from "../../src/platform/resource-changes.ts";

const tick = () => new Promise((resolve) => setTimeout(resolve, 10));
function setup() {
  setRequestConnectionEpoch(1);
  updateConnectionState({ live: "idle", compatible: true, identityVerified: true, transitioning: false, network: "online" });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(["deployment-probe", "principal"], { authed: true, principal: { id: "alice" } });
  const listeners = new Set();
  const port = {
    owner: "main",
    state: async () => ({ type: "state", state: "connecting", epoch: 1 }),
    observe(listener) { listeners.add(listener); return () => listeners.delete(listener); },
    emit(notice) { for (const listener of [...listeners]) listener(notice); },
  };
  const stop = initializeResourceChanges(client, port);
  return { client, port, listeners, close() { stop(); client.clear(); updateConnectionState({ live: "idle", identityVerified: true, transitioning: false }); } };
}

test("resource notices refetch matching reads only and never execute a mutation", async () => {
  const f = setup();
  const calls = { message: 0, work: 0, writes: 0 };
  const message = new QueryObserver(f.client, {
    queryKey: ["message", "list", "open"], queryFn: async () => ({ count: ++calls.message }),
  });
  const work = new QueryObserver(f.client, {
    queryKey: ["work", "task", "1"], queryFn: async () => ({ count: ++calls.work }),
  });
  const stopMessage = message.subscribe(() => {}), stopWork = work.subscribe(() => {});
  await Promise.all([message.refetch(), work.refetch()]);
  await tick();
  calls.message = calls.work = 0;
  f.port.emit({ type: "state", state: "live", epoch: 1 });
  f.port.emit({ type: "change", change: { resource: "message", id: "message://msg_1", sequence: 1 }, epoch: 1 });
  await tick();
  assert.equal(calls.message, 1);
  assert.equal(calls.work, 0);
  assert.equal(calls.writes, 0);
  assert.equal(fallbackPoll(15000), false);
  f.port.emit({ type: "state", state: "degraded", epoch: 1 });
  assert.equal(fallbackPoll(15000), 15000);
  stopMessage(); stopWork(); f.close();
});

test("a live stream cancels an already scheduled fallback poll", async () => {
  const f = setup();
  let calls = 0;
  const observer = new QueryObserver(f.client, {
    queryKey: ["hub", "poll-cancellation"],
    queryFn: async () => ++calls,
    refetchInterval: () => fallbackPoll(30),
  });
  const stop = observer.subscribe(() => {});
  await tick();
  f.port.emit({ type: "state", state: "live", epoch: 1 });
  const settled = calls;
  await new Promise((resolve) => setTimeout(resolve, 80));
  assert.equal(calls, settled);
  stop(); f.close();
});

test("each fresh connection ready invalidates all current reads", async () => {
  const f = setup();
  let calls = 0;
  const observer = new QueryObserver(f.client, { queryKey: ["work", "board"], queryFn: async () => ++calls });
  const stop = observer.subscribe(() => {});
  await observer.refetch();
  const initial = calls;
  f.port.emit({ type: "reset", epoch: 1 });
  await tick();
  assert.equal(calls, initial + 1);
  f.port.emit({ type: "reset", epoch: 1 });
  await tick();
  assert.equal(calls, initial + 2);
  stop(); f.close();
});

test("foreign epochs cannot refresh or re-establish an old account's live state", async () => {
  const f = setup();
  f.client.setQueryData(["message", "get", "private"], { seen: true });
  f.port.emit({ type: "state", state: "live", epoch: 0 });
  f.port.emit({ type: "reset", epoch: 0 });
  assert.notEqual(connectionState().live, "live");
  assert.equal(f.client.getQueryState(["message", "get", "private"]).isInvalidated, false);
  f.close();
});

test("live authorization loss erases private data and blocks writes before a new identity reply", async () => {
  const f = setup();
  f.client.setQueryData(["message", "list"], { private: "alice" });
  f.port.emit({ type: "identity", epoch: 1 });
  assert.equal(f.client.getQueryData(["message", "list"]), undefined);
  assert.equal(connectionState().identityVerified, false);
  assert.equal(connectionState().transitioning, true);
  assert.equal(f.listeners.size, 0);
  await tick();
  f.close();
});

test("restored but unverified cache never opens a page stream", () => {
  const f = setup();
  updateConnectionState({ identityVerified: false });
  assert.equal(f.listeners.size, 0);
  updateConnectionState({ identityVerified: true });
  assert.equal(f.listeners.size, 1);
  f.close();
});

test("closed event contract and dependent team, files, mobile reads", () => {
  assert.equal(isResourceChange({ resource: "message", id: "msg_1", sequence: 1 }), true);
  for (const invalid of [
    { resource: "unknown", id: "x", sequence: 1 },
    { resource: "message", id: "x", sequence: 0 },
    { resource: "message", id: "x", sequence: 1, body: "private" },
    { resource: "message", id: "\ud800", sequence: 1 },
  ]) assert.equal(isResourceChange(invalid), false);
  assert.equal(resourceAffectsQuery("team", ["space", "page"]), true);
  assert.equal(resourceAffectsQuery("space", ["space-files", "tree"]), true);
  assert.equal(resourceAffectsQuery("work", ["mobile-next", "work"]), true);
  assert.equal(resourceAffectsQuery("work", ["space-files", "change-history"]), true);
  assert.equal(resourceAffectsQuery("team", ["space-files", "change-history"]), true);
  assert.equal(resourceAffectsQuery("message", ["work", "board"]), false);
});
